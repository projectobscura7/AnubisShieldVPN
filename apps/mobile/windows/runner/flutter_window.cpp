#include "flutter_window.h"

#include <optional>
#include <string>
#include <thread>

#include <flutter/encodable_value.h>
#include <flutter/method_channel.h>
#include <flutter/standard_method_codec.h>

#include "flutter/generated_plugin_registrant.h"

FlutterWindow::FlutterWindow(const flutter::DartProject& project)
    : project_(project) {}

FlutterWindow::~FlutterWindow() = default;

bool FlutterWindow::OnCreate() {
  if (!Win32Window::OnCreate()) {
    return false;
  }

  RECT frame = GetClientArea();

  flutter_controller_ = std::make_unique<flutter::FlutterViewController>(
      frame.right - frame.left, frame.bottom - frame.top, project_);
  if (!flutter_controller_->engine() || !flutter_controller_->view()) {
    return false;
  }

  RegisterPlugins(flutter_controller_->engine());
  SetChildContent(flutter_controller_->view()->GetNativeWindow());

  // Register custom method channels for VPN and tray
  RegisterMethodChannels();

  // Create system tray icon
  tray_ = std::make_unique<SystemTrayHandler>(GetHandle(), kTrayCallbackMsg);
  tray_->Create();

  flutter_controller_->engine()->SetNextFrameCallback([&]() {
    this->Show();
  });

  flutter_controller_->ForceRedraw();
  return true;
}

void FlutterWindow::OnDestroy() {
  tray_.reset();

  if (flutter_controller_) {
    flutter_controller_ = nullptr;
  }

  Win32Window::OnDestroy();
}

LRESULT
FlutterWindow::MessageHandler(HWND hwnd, UINT const message,
                              WPARAM const wparam,
                              LPARAM const lparam) noexcept {
  if (flutter_controller_) {
    std::optional<LRESULT> result =
        flutter_controller_->HandleTopLevelWindowProc(hwnd, message, wparam,
                                                      lparam);
    if (result) {
      return *result;
    }
  }

  switch (message) {
    case WM_FONTCHANGE:
      flutter_controller_->engine()->ReloadSystemFonts();
      break;

    case kTrayCallbackMsg:
      if (lparam == WM_RBUTTONUP || lparam == WM_LBUTTONUP) {
        // Show context menu via Dart side — the tray manager handles menu logic
        HMENU hMenu = CreatePopupMenu();
        POINT pt;
        GetCursorPos(&pt);

        std::string connectLabel = vpn_connected_ ? "Disconnect" : "Connect";
        AppendMenuA(hMenu, MF_STRING, 1, connectLabel.c_str());
        AppendMenuA(hMenu, MF_SEPARATOR, 0, nullptr);
        AppendMenuA(hMenu, MF_STRING, 2, "Quit AnubisShield");

        SetForegroundWindow(hwnd);
        int cmd = TrackPopupMenu(hMenu, TPM_RETURNCMD | TPM_NONOTIFY,
                                 pt.x, pt.y, 0, hwnd, nullptr);
        DestroyMenu(hMenu);

        if (cmd == 1) {
          // Toggle connect/disconnect
          auto channel = std::make_unique<flutter::MethodChannel<flutter::EncodableValue>>(
              flutter_controller_->engine()->messenger(),
              "anubis/tray",
              &flutter::StandardMethodCodec::GetInstance());
          std::string event = vpn_connected_ ? "onDisconnect" : "onConnect";
          channel->InvokeMethod(event, nullptr);
        } else if (cmd == 2) {
          PostQuitMessage(0);
        }
      }
      break;
  }

  return Win32Window::MessageHandler(hwnd, message, wparam, lparam);
}

void FlutterWindow::RegisterMethodChannels() {
  auto messenger = flutter_controller_->engine()->messenger();

  // VPN channel — handles WireGuard tunnel management
  auto vpnChannel = std::make_unique<flutter::MethodChannel<flutter::EncodableValue>>(
      messenger, "anubis/vpn", &flutter::StandardMethodCodec::GetInstance());

  vpnChannel->SetMethodCallHandler(
      [this](const auto& call, auto result) {
        HandleVpnMethodCall(call.method_name(), call.arguments(), std::move(result));
      });

  // Tray channel — handles system tray updates from Dart
  auto trayChannel = std::make_unique<flutter::MethodChannel<flutter::EncodableValue>>(
      messenger, "anubis/tray", &flutter::StandardMethodCodec::GetInstance());

  trayChannel->SetMethodCallHandler(
      [this](const auto& call, auto result) {
        HandleTrayMethodCall(call.method_name(), call.arguments(), std::move(result));
      });
}

void FlutterWindow::HandleVpnMethodCall(
    const std::string& method,
    const flutter::EncodableValue* arguments,
    std::unique_ptr<flutter::MethodResult<flutter::EncodableValue>> result) {

  std::lock_guard<std::mutex> lock(vpn_mutex_);

  if (method == "connect") {
    // Delegate to wireguard.exe for tunnel management
    // The config is passed from Dart side
    std::thread([this]() {
      // VPN connect is handled by the Dart-side VpnServiceWindows class
      // which calls wireguard.exe directly. This channel is for mobile-style
      // platform calls — on desktop, VpnServiceWindows handles this.
      vpn_connected_ = true;
    }).detach();

    result->Success(flutter::EncodableValue(true));

  } else if (method == "disconnect") {
    vpn_connected_ = false;
    result->Success(flutter::EncodableValue(true));

  } else if (method == "getTunnelState") {
    flutter::EncodableMap state;
    state[flutter::EncodableValue("mode")] =
        flutter::EncodableValue(vpn_connected_ ? "wireguard" : "disconnected");
    state[flutter::EncodableValue("active")] =
        flutter::EncodableValue(vpn_connected_);
    state[flutter::EncodableValue("endpoint")] =
        flutter::EncodableValue(vpn_config_path_);
    result->Success(flutter::EncodableValue(state));

  } else {
    result->NotImplemented();
  }
}

void FlutterWindow::HandleTrayMethodCall(
    const std::string& method,
    const flutter::EncodableValue* arguments,
    std::unique_ptr<flutter::MethodResult<flutter::EncodableValue>> result) {

  if (method == "initTray") {
    result->Success();

  } else if (method == "updateTray") {
    if (arguments && std::holds_alternative<flutter::EncodableMap>(*arguments)) {
      const auto& map = std::get<flutter::EncodableMap>(*arguments);
      bool connected = false;
      std::string endpoint;

      auto connIter = map.find(flutter::EncodableValue("connected"));
      if (connIter != map.end() &&
          std::holds_alternative<bool>(connIter->second)) {
        connected = std::get<bool>(connIter->second);
      }

      auto epIter = map.find(flutter::EncodableValue("endpoint"));
      if (epIter != map.end() &&
          std::holds_alternative<std::string>(epIter->second)) {
        endpoint = std::get<std::string>(epIter->second);
      }

      if (tray_) {
        tray_->UpdateState(connected, endpoint);
      }
    }
    result->Success();

  } else if (method == "notify") {
    if (arguments && std::holds_alternative<flutter::EncodableMap>(*arguments)) {
      const auto& map = std::get<flutter::EncodableMap>(*arguments);
      std::string title, body;

      auto titleIter = map.find(flutter::EncodableValue("title"));
      if (titleIter != map.end() &&
          std::holds_alternative<std::string>(titleIter->second)) {
        title = std::get<std::string>(titleIter->second);
      }

      auto bodyIter = map.find(flutter::EncodableValue("body"));
      if (bodyIter != map.end() &&
          std::holds_alternative<std::string>(bodyIter->second)) {
        body = std::get<std::string>(bodyIter->second);
      }

      if (tray_) {
        tray_->ShowNotification(title, body);
      }
    }
    result->Success();

  } else if (method == "removeTray") {
    tray_.reset();
    result->Success();

  } else {
    result->NotImplemented();
  }
}
