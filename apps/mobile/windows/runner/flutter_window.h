#ifndef RUNNER_FLUTTER_WINDOW_H_
#define RUNNER_FLUTTER_WINDOW_H_

#include <flutter/dart_project.h>
#include <flutter/flutter_view_controller.h>
#include <flutter/encodable_value.h>
#include <flutter/method_channel.h>
#include <flutter/method_result.h>

#include <memory>
#include <mutex>

#include "win32_window.h"
#include "system_tray_handler.h"

/// Hosts the Flutter view with system tray and VPN method channel support.
class FlutterWindow : public Win32Window {
 public:
  explicit FlutterWindow(const flutter::DartProject& project);
  virtual ~FlutterWindow();

 protected:
  bool OnCreate() override;
  void OnDestroy() override;
  LRESULT MessageHandler(HWND window, UINT const message, WPARAM const wparam,
                         LPARAM const lparam) noexcept override;

 private:
  flutter::DartProject project_;
  std::unique_ptr<flutter::FlutterViewController> flutter_controller_;

  // System tray
  std::unique_ptr<SystemTrayHandler> tray_;
  static constexpr UINT kTrayCallbackMsg = WM_APP + 1;

  // Method channel plumbing
  void RegisterMethodChannels();
  void HandleVpnMethodCall(const std::string& method,
                           const flutter::EncodableValue* arguments,
                           std::unique_ptr<flutter::MethodResult<flutter::EncodableValue>> result);
  void HandleTrayMethodCall(const std::string& method,
                            const flutter::EncodableValue* arguments,
                            std::unique_ptr<flutter::MethodResult<flutter::EncodableValue>> result);

  // VPN state
  std::mutex vpn_mutex_;
  bool vpn_connected_ = false;
  std::string vpn_config_path_;
};

#endif  // RUNNER_FLUTTER_WINDOW_H_
