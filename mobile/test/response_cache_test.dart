import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:tickizer/services/response_cache.dart';
import 'package:tickizer/theme.dart';
import 'package:tickizer/widgets/common.dart';

Widget _host(Widget child) => MaterialApp(
  theme: buildLightTheme(),
  home: Scaffold(body: child),
);

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  test('saved responses come back, and only the newest are kept', () async {
    final cache = ResponseCache(maxEntries: 2);
    await cache.write('/api/indices', {'indices': []});
    expect((await cache.read('/api/indices'))!.$1, {'indices': []});
    expect(await cache.read('/api/never'), isNull);

    await Future<void>.delayed(const Duration(milliseconds: 5));
    await cache.write('/api/exchanges', {'exchanges': []});
    await Future<void>.delayed(const Duration(milliseconds: 5));
    await cache.write('/api/movers', {'gainers': []});
    expect(await cache.read('/api/indices'), isNull); // oldest dropped
    expect(await cache.read('/api/movers'), isNotNull);
  });

  testWidgets('the saved copy shows at once, then the fresh data replaces it', (tester) async {
    final fresh = Completer<String>();
    await tester.pumpWidget(
      _host(CachedView<String>(saved: Future.value('saved prices'), fresh: fresh.future, builder: (_, s) => Text(s))),
    );
    await tester.pump();
    expect(find.text('saved prices'), findsOneWidget);
    expect(find.text('Updating…'), findsOneWidget);

    fresh.complete('fresh prices');
    await tester.pump();
    expect(find.text('fresh prices'), findsOneWidget);
    expect(find.text('Updating…'), findsNothing);
  });

  testWidgets('a failed refresh keeps the saved copy with a retry', (tester) async {
    var retried = false;
    final fresh = Completer<String>();
    await tester.pumpWidget(
      _host(
        CachedView<String>(
          saved: Future.value('saved prices'),
          fresh: fresh.future,
          builder: (_, s) => Text(s),
          onRetry: () => retried = true,
        ),
      ),
    );
    await tester.pump();
    fresh.completeError(Exception('offline')); // the network fails after the screen is showing
    await tester.pump();
    expect(find.text('saved prices'), findsOneWidget);
    expect(find.text('Couldn’t refresh · showing saved data'), findsOneWidget);
    await tester.tap(find.text('Retry'));
    expect(retried, isTrue);
  });

  testWidgets('without a saved copy it loads like before', (tester) async {
    final fresh = Completer<String>();
    await tester.pumpWidget(
      _host(CachedView<String>(saved: Future.value(null), fresh: fresh.future, builder: (_, s) => Text(s), loading: const Text('loading'))),
    );
    await tester.pump();
    expect(find.text('loading'), findsOneWidget);
    fresh.complete('fresh prices');
    await tester.pump();
    await tester.pump(); // the result lands on the next frame
    expect(find.text('fresh prices'), findsOneWidget);
  });
}
