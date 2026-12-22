#ifndef SYSTEM_TRAY_HANDLER_H_
#define SYSTEM_TRAY_HANDLER_H_

#include <windows.h>
#include <string>

/// Manages a Windows system tray icon with context menu for the VPN app.
///
/// Provides one-click connect/disconnect via tray menu and reflects
/// tunnel state through icon changes (green = connected, grey = disconnected).
class SystemTrayHandler {
 public:
  SystemTrayHandler(HWND hwnd, UINT wm_tray_callback);
  ~SystemTrayHandler();

  /// Create the tray icon. Call once after window creation.
  void Create();

  /// Remove the tray icon. Call on app shutdown.
  void Remove();

  /// Update the icon to reflect connection state.
  /// connected=true shows green shield, false shows grey shield.
  void UpdateState(bool connected, const std::string& endpoint);

  /// Show a balloon notification.
  void ShowNotification(const std::string& title, const std::string& body);

 private:
  HWND hwnd_;
  UINT wm_tray_callback_;
  NOTIFYICONDATAA nid_{};
  bool created_ = false;
  bool connected_ = false;

  static constexpr UINT kTrayIconId = 1001;

  void RecreateIcon();
  HICON LoadShieldIcon(bool connected);
};

#endif  // SYSTEM_TRAY_HANDLER_H_
