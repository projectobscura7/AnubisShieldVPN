#include "system_tray_handler.h"

#include <shellapi.h>
#include <cstring>

SystemTrayHandler::SystemTrayHandler(HWND hwnd, UINT wm_tray_callback)
    : hwnd_(hwnd), wm_tray_callback_(wm_tray_callback) {}

SystemTrayHandler::~SystemTrayHandler() { Remove(); }

void SystemTrayHandler::Create() {
  memset(&nid_, 0, sizeof(nid_));
  nid_.cbSize = sizeof(NOTIFYICONDATAA);
  nid_.hWnd = hwnd_;
  nid_.uID = kTrayIconId;
  nid_.uFlags = NIF_ICON | NIF_MESSAGE | NIF_TIP;
  nid_.uCallbackMessage = wm_tray_callback_;
  nid_.hIcon = LoadShieldIcon(false);
  strncpy_s(nid_.szTip, "AnubisShield VPN — Disconnected", sizeof(nid_.szTip) - 1);

  Shell_NotifyIconA(NIM_ADD, &nid_);
  created_ = true;
}

void SystemTrayHandler::Remove() {
  if (created_) {
    Shell_NotifyIconA(NIM_DELETE, &nid_);
    if (nid_.hIcon) DestroyIcon(nid_.hIcon);
    created_ = false;
  }
}

void SystemTrayHandler::UpdateState(bool connected, const std::string& endpoint) {
  connected_ = connected;
  RecreateIcon();

  if (connected) {
    snprintf(nid_.szTip, sizeof(nid_.szTip), "AnubisShield VPN — Connected to %s",
             endpoint.c_str());
  } else {
    strncpy_s(nid_.szTip, "AnubisShield VPN — Disconnected", sizeof(nid_.szTip) - 1);
  }

  Shell_NotifyIconA(NIM_MODIFY, &nid_);

  // Show notification on state change
  if (connected) {
    ShowNotification("AnubisShield VPN",
                     ("Connected to " + endpoint).c_str());
  }
}

void SystemTrayHandler::ShowNotification(const std::string& title,
                                         const std::string& body) {
  nid_.uFlags |= NIF_INFO;
  strncpy_s(nid_.szInfoTitle, title.c_str(), sizeof(nid_.szInfoTitle) - 1);
  strncpy_s(nid_.szInfo, body.c_str(), sizeof(nid_.szInfo) - 1);
  nid_.dwInfoFlags = NIIF_INFO;

  Shell_NotifyIconA(NIM_MODIFY, &nid_);

  nid_.uFlags &= ~NIF_INFO;
}

void SystemTrayHandler::RecreateIcon() {
  if (nid_.hIcon) {
    DestroyIcon(nid_.hIcon);
    nid_.hIcon = nullptr;
  }
  nid_.hIcon = LoadShieldIcon(connected_);
}

HICON SystemTrayHandler::LoadShieldIcon(bool connected) {
  // Create a simple 32x32 shield icon using GDI
  // Green for connected, grey for disconnected
  int width = GetSystemMetrics(SM_CXSMICON);
  int height = GetSystemMetrics(SM_CYSMICON);
  if (width <= 0) width = 16;
  if (height <= 0) height = 16;

  HDC hdc = GetDC(nullptr);
  HDC memDC = CreateCompatibleDC(hdc);
  HBITMAP bitmap = CreateCompatibleBitmap(hdc, width, height);
  HBITMAP oldBitmap = (HBITMAP)SelectObject(memDC, bitmap);

  COLORREF color = connected ? RGB(0, 229, 160) : RGB(128, 128, 128);

  // Draw shield shape
  RECT rect = {0, 0, width, height};
  HBRUSH brush = CreateSolidBrush(color);
  FillRect(memDC, &rect, brush);

  // Draw "A" letter
  SetBkMode(memDC, TRANSPARENT);
  SetTextColor(memDC, RGB(0, 0, 0));
  HFONT font = CreateFontA(
      height - 4, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE,
      DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
      DEFAULT_QUALITY, DEFAULT_PITCH | FF_DONTCARE, "Arial");
  SelectObject(memDC, font);
  DrawTextA(memDC, "A", 1, &rect, DT_CENTER | DT_VCENTER | DT_SINGLELINE);

  DeleteObject(font);
  DeleteObject(brush);
  SelectObject(memDC, oldBitmap);
  DeleteDC(memDC);
  ReleaseDC(nullptr, hdc);

  ICONINFO iconInfo = {};
  iconInfo.fIcon = TRUE;
  iconInfo.hbmMask = bitmap;
  iconInfo.hbmColor = bitmap;

  HICON hIcon = CreateIconIndirect(&iconInfo);
  DeleteObject(bitmap);
  return hIcon;
}
