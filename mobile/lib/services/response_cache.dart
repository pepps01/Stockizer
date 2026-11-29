import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

/// The last good response for an API path, kept on the device so a screen can
/// show it the moment it opens and swap in fresh data when the request lands.
/// Only small public market responses are kept, and only the newest
/// [maxEntries]. Any storage error is ignored: this is only a cache.
class ResponseCache {
  ResponseCache({this.maxEntries = 40});

  final int maxEntries;
  static const _prefix = 'response_cache:';
  Future<SharedPreferences>? _prefs;

  Future<SharedPreferences> get _store => _prefs ??= SharedPreferences.getInstance();

  /// The saved body for [path] and when it was saved, or null.
  Future<(Object?, DateTime)?> read(String path) async {
    try {
      final raw = (await _store).getString('$_prefix$path');
      if (raw == null) return null;
      final entry = jsonDecode(raw) as Map<String, dynamic>;
      return (entry['body'], DateTime.fromMillisecondsSinceEpoch(entry['at'] as int));
    } catch (_) {
      return null;
    }
  }

  Future<void> write(String path, Object? body) async {
    try {
      final prefs = await _store;
      await prefs.setString('$_prefix$path', jsonEncode({'at': DateTime.now().millisecondsSinceEpoch, 'body': body}));
      await _trim(prefs);
    } catch (_) {
      // Unencodable or storage full: skip saving this one.
    }
  }

  Future<void> _trim(SharedPreferences prefs) async {
    final keys = prefs.getKeys().where((k) => k.startsWith(_prefix)).toList();
    if (keys.length <= maxEntries) return;
    int savedAt(String key) {
      try {
        return (jsonDecode(prefs.getString(key)!) as Map<String, dynamic>)['at'] as int;
      } catch (_) {
        return 0;
      }
    }

    keys.sort((a, b) => savedAt(a).compareTo(savedAt(b)));
    for (final key in keys.take(keys.length - maxEntries)) {
      await prefs.remove(key);
    }
  }
}
