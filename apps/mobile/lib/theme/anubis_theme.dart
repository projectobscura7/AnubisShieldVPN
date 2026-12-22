import 'package:flutter/material.dart';

class AnubisPalette {
  static const Color ink = Color(0xFF0B1020);
  static const Color slate = Color(0xFF2B344A);
  static const Color dusk = Color(0xFF33435F);
  static const Color mist = Color(0xFFECF0F8);
  static const Color surface = Color(0xFFF7F9FC);
  static const Color sky = Color(0xFF2D7FF9);
  static const Color cyan = Color(0xFF25B9E2);
  static const Color ember = Color(0xFFF5735E);
  static const Color mint = Color(0xFF33C58B);

  // Dark theme additions
  static const Color darkBg = Color(0xFF0D1117);
  static const Color darkSurface = Color(0xFF161B22);
  static const Color darkCard = Color(0xFF1C2129);
  static const Color darkBorder = Color(0xFF30363D);
  static const Color darkInput = Color(0xFF0D1117);
  static const Color textLight = Color(0xFFE6EDF3);
  static const Color textMuted = Color(0xFF8B949E);
}

ThemeData buildAnubisTheme() {
  final colorScheme = ColorScheme.fromSeed(
    seedColor: AnubisPalette.sky,
    brightness: Brightness.dark,
  ).copyWith(
    primary: AnubisPalette.sky,
    secondary: AnubisPalette.cyan,
    tertiary: AnubisPalette.mint,
    surface: AnubisPalette.darkSurface,
    error: AnubisPalette.ember,
    onPrimary: Colors.white,
    onSurface: AnubisPalette.textLight,
  );

  final baseText = ThemeData.dark().textTheme;

  return ThemeData(
    useMaterial3: true,
    colorScheme: colorScheme,
    pageTransitionsTheme: const PageTransitionsTheme(
      builders: <TargetPlatform, PageTransitionsBuilder>{
        TargetPlatform.android: _AnubisPageTransitionBuilder(),
        TargetPlatform.iOS: _AnubisPageTransitionBuilder(),
        TargetPlatform.linux: _AnubisPageTransitionBuilder(),
        TargetPlatform.macOS: _AnubisPageTransitionBuilder(),
        TargetPlatform.windows: _AnubisPageTransitionBuilder(),
      },
    ),
    scaffoldBackgroundColor: AnubisPalette.darkBg,
    textTheme: baseText.copyWith(
      headlineLarge: baseText.headlineLarge?.copyWith(
        fontSize: 40,
        height: 1.05,
        color: AnubisPalette.textLight,
        fontWeight: FontWeight.w700,
      ),
      headlineMedium: baseText.headlineMedium?.copyWith(
        fontSize: 30,
        height: 1.1,
        color: AnubisPalette.textLight,
        fontWeight: FontWeight.w700,
      ),
      titleLarge: baseText.titleLarge?.copyWith(
        fontWeight: FontWeight.w700,
        color: AnubisPalette.textLight,
      ),
      titleMedium: baseText.titleMedium?.copyWith(
        fontWeight: FontWeight.w700,
        color: AnubisPalette.textLight,
      ),
      bodyLarge: baseText.bodyLarge?.copyWith(
        color: AnubisPalette.textMuted,
        fontWeight: FontWeight.w500,
      ),
      bodyMedium: baseText.bodyMedium?.copyWith(
        color: AnubisPalette.textMuted,
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: AnubisPalette.darkInput,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: BorderSide(color: AnubisPalette.darkBorder),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: BorderSide(color: AnubisPalette.darkBorder),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: BorderSide(color: AnubisPalette.sky, width: 1.4),
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
      labelStyle: TextStyle(color: AnubisPalette.textMuted),
    ),
    cardTheme: CardThemeData(
      color: AnubisPalette.darkCard,
      elevation: 0,
      shadowColor: Colors.transparent,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(22),
        side: BorderSide(color: AnubisPalette.darkBorder),
      ),
    ),
    appBarTheme: AppBarTheme(
      backgroundColor: Colors.transparent,
      foregroundColor: AnubisPalette.textLight,
      elevation: 0,
      scrolledUnderElevation: 0,
      titleTextStyle: baseText.titleLarge?.copyWith(
        color: AnubisPalette.textLight,
        fontWeight: FontWeight.w700,
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        padding: const EdgeInsets.symmetric(vertical: 16, horizontal: 22),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        textStyle: baseText.titleMedium?.copyWith(fontWeight: FontWeight.w700),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: AnubisPalette.textLight,
        side: BorderSide(color: AnubisPalette.darkBorder),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 14),
      ),
    ),
  );
}

class _AnubisPageTransitionBuilder extends PageTransitionsBuilder {
  const _AnubisPageTransitionBuilder();

  @override
  Widget buildTransitions<T>(
    PageRoute<T> route,
    BuildContext context,
    Animation<double> animation,
    Animation<double> secondaryAnimation,
    Widget child,
  ) {
    final reduceMotion = MediaQuery.maybeOf(context)?.disableAnimations ?? false;
    if (reduceMotion) {
      return child;
    }

    final fade = CurvedAnimation(parent: animation, curve: Curves.easeOutCubic);
    final slide = Tween<Offset>(begin: const Offset(0.03, 0), end: Offset.zero).animate(
      CurvedAnimation(parent: animation, curve: Curves.easeOutCubic),
    );

    return FadeTransition(
      opacity: fade,
      child: SlideTransition(position: slide, child: child),
    );
  }
}
