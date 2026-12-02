import 'dart:math' as math;

import 'package:flutter/material.dart';

class GoogleLogoIcon extends StatelessWidget {
  final double size;

  const GoogleLogoIcon({super.key, this.size = 18});

  @override
  Widget build(BuildContext context) {
    return CustomPaint(
      size: Size.square(size),
      painter: _GoogleLogoPainter(),
    );
  }
}

class _GoogleLogoPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = size.shortestSide * 0.39;
    final bounds = Rect.fromCircle(center: center, radius: radius);
    const segments = [
      (Color(0xFFEA4335), -3 * math.pi / 4),
      (Color(0xFFFBBC05), -math.pi / 4),
      (Color(0xFF34A853), math.pi / 4),
      (Color(0xFF4285F4), 3 * math.pi / 4),
    ];

    for (final (color, startAngle) in segments) {
      canvas.drawArc(
        bounds,
        startAngle,
        math.pi / 2,
        false,
        Paint()
          ..color = color
          ..style = PaintingStyle.stroke
          ..strokeWidth = size.shortestSide * 0.18
          ..strokeCap = StrokeCap.butt,
      );
    }

    canvas.drawLine(
      center,
      Offset(size.width * 0.9, center.dy),
      Paint()
        ..color = const Color(0xFF4285F4)
        ..strokeWidth = size.shortestSide * 0.18
        ..strokeCap = StrokeCap.butt,
    );
  }

  @override
  bool shouldRepaint(covariant _GoogleLogoPainter oldDelegate) => false;
}
