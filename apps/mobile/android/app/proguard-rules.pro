# AnubisShield VPN — ProGuard / R8 rules

# Keep Flutter embedding
-keep class io.flutter.** { *; }
-keep class io.flutter.embedding.** { *; }

# Keep VPN service and main activity
-keep class com.anubisshield.vpn.AnubisVpnService { *; }
-keep class com.anubisshield.vpn.MainActivity { *; }

# Keep Kotlin metadata
-keepattributes *Annotation*
-keepattributes SourceFile,LineNumberTable
-keepattributes Signature
-keepattributes Exceptions

# Keep coroutines
-keep class kotlinx.coroutines.** { *; }

# Keep serialization models
-keepclassmembers class * {
    @com.google.gson.annotations.SerializedName <fields>;
}
