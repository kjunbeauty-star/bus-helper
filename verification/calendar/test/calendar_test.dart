import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  setUpAll(() async {
    final bytes = await File('C:/Windows/Fonts/malgun.ttf').readAsBytes();
    await (FontLoader('KoreanVerification')..addFont(Future.value(ByteData.sublistView(bytes)))).load();
  });

  Widget sample({required bool fixed, required double scale, required String label,
    required bool header}) {
    final text = Text(label, key: const Key('text'), softWrap: false,
      style: const TextStyle(fontFamily: 'KoreanVerification', fontSize: 10));
    return MaterialApp(home: MediaQuery(data: MediaQueryData(textScaler: TextScaler.linear(scale)),
      child: Scaffold(body: Center(child: SizedBox(width: 56, height: 125,
        child: Stack(children: [
          if (header) Positioned(left: 1, right: 1, top: 1,
            height: fixed ? 14 : null,
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [text]))
          else Positioned(left: 1, right: 1, top: 19, bottom: 0,
            child: Column(children: [
              Expanded(child: Center(child: SizedBox(height: fixed ? 15 : null,
                child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [text])))),
              const Expanded(child: SizedBox()), const Expanded(child: SizedBox()),
              const Expanded(child: SizedBox()),
            ])),
        ]))))));
  }

  testWidgets('old height clips scaled text; natural height preserves full line in same quarter', (tester) async {
    for (final header in [true, false]) {
      for (final label in header ? ['28', '30'] : ['오전', '오후', '계양역', '05:30']) {
        for (final scale in [1.0, 1.3, 1.5]) {
          await tester.pumpWidget(sample(fixed: true, scale: scale, label: label, header: header));
          final old = tester.renderObject<RenderParagraph>(find.descendant(
            of: find.byKey(const Key('text')), matching: find.byType(RichText)));
          final painter = TextPainter(text: old.text, textDirection: TextDirection.ltr,
            textScaler: old.textScaler)..layout(maxWidth: 54);
          final requiredHeight = painter.height;
          final oldHeight = old.size.height;
          if (scale == 1.5) expect(oldHeight, lessThan(requiredHeight));
          await tester.pumpWidget(sample(fixed: false, scale: scale, label: label, header: header));
          final current = tester.renderObject<RenderParagraph>(find.descendant(
            of: find.byKey(const Key('text')), matching: find.byType(RichText)));
          expect(current.size.height, greaterThanOrEqualTo(requiredHeight - .01),
            reason: '$label scale=$scale old=$oldHeight needed=$requiredHeight');
          expect(tester.takeException(), isNull);
          print('$label scale=$scale old=$oldHeight natural=${current.size.height} needed=$requiredHeight');
        }
      }
    }
  });
}
