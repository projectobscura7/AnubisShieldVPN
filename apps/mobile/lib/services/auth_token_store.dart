import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

const _authTokenKey = 'auth_token';
const _refreshTokenKey = 'refresh_token';

class AuthTokenStore {
  AuthTokenStore({FlutterSecureStorage? secureStorage})
      : _secureStorage = secureStorage ??
            const FlutterSecureStorage(
              aOptions: AndroidOptions(encryptedSharedPreferences: true),
            );

  final FlutterSecureStorage _secureStorage;

  Future<String?> readToken() async {
    return _secureStorage.read(key: _authTokenKey);
  }

  Future<String?> readRefreshToken() async {
    return _secureStorage.read(key: _refreshTokenKey);
  }

  Future<void> writeToken(String token) {
    return _secureStorage.write(key: _authTokenKey, value: token);
  }

  Future<void> writeRefreshToken(String token) {
    return _secureStorage.write(key: _refreshTokenKey, value: token);
  }

  Future<void> deleteToken() {
    return _secureStorage.delete(key: _authTokenKey);
  }

  Future<void> deleteRefreshToken() {
    return _secureStorage.delete(key: _refreshTokenKey);
  }

  Future<void> deleteAllTokens() async {
    await deleteToken();
    await deleteRefreshToken();
  }

  Future<String?> migrateFromSharedPreferences() async {
    final existing = await readToken();
    if (existing != null && existing.isNotEmpty) {
      return existing;
    }

    final prefs = await SharedPreferences.getInstance();
    final legacy = prefs.getString(_authTokenKey);
    if (legacy == null || legacy.isEmpty) {
      return null;
    }

    await writeToken(legacy);
    await prefs.remove(_authTokenKey);
    return legacy;
  }
}
