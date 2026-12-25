import 'package:flet/flet.dart';
import 'package:flutter/widgets.dart';

/// 휴대폰의 글자 크기 설정과 상관없이 안쪽 글자를 앱이 정한 크기로 그린다.
class FixedTextScaleControl extends StatelessWidget {
  final Control control;

  const FixedTextScaleControl({super.key, required this.control});

  @override
  Widget build(BuildContext context) {
    return LayoutControl(
      control: control,
      child: MediaQuery.withNoTextScaling(
        child: control.buildWidget("content") ?? const SizedBox.shrink(),
      ),
    );
  }
}
