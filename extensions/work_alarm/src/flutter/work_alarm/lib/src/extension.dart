import 'package:flet/flet.dart';
import 'package:flutter/widgets.dart';

import 'fixed_text_scale.dart';
import 'work_alarm_service.dart';

class Extension extends FletExtension {
  @override
  Widget? createWidget(Key? key, Control control) {
    switch (control.type) {
      case "FixedTextScale":
        return FixedTextScaleControl(key: key, control: control);
      default:
        return null;
    }
  }

  @override
  FletService? createService(Control control) {
    switch (control.type) {
      case "WorkAlarmService":
        return WorkAlarmServiceControl(control: control);
      default:
        return null;
    }
  }
}
