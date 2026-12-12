# -*- coding: utf-8 -*-
"""Генерирует mic_off.ico для трея — микрофончик с красным перечёркнутым кругом."""
from PIL import Image, ImageDraw

S = 512
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

BLUE = (59, 130, 246, 255)      # круг
DARK = (37, 99, 235, 255)
WHITE = (255, 255, 255, 255)

# круглая подложка с лёгким градиентом (два полукруга)
d.ellipse([16, 16, S - 16, S - 16], fill=DARK)
d.pieslice([16, 16, S - 16, S - 16], 180, 360, fill=BLUE)

# микрофон: тело (скруглённый прямоугольник) + дужка + ножка + подставка
cx = S // 2
body_w, body_h = 120, 210
bx0, by0 = cx - body_w // 2, 120
bx1, by1 = cx + body_w // 2, by0 + body_h
d.rounded_rectangle([bx0, by0, bx1, by1], radius=body_w // 2, fill=WHITE)

arc_box = [cx - 95, by1 - 70, cx + 95, by1 + 120]
d.arc(arc_box, 20, 160, fill=WHITE, width=34)
d.line([cx, by1 + 105, cx, by1 + 160], fill=WHITE, width=34)
d.line([cx - 60, by1 + 160, cx + 60, by1 + 160], fill=WHITE, width=34)

# красный знак «выключено» — круг + диагональная черта поверх всего
RED = (239, 68, 68, 255)
d.ellipse([S - 200, S - 200, S - 24, S - 24], fill=RED, outline=(255, 255, 255, 255), width=14)
d.line([S - 176, S - 176, S - 48, S - 48], fill=(255, 255, 255, 255), width=26)

img = img.resize((256, 256), Image.LANCZOS)
img.save("mic_off.ico",
         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("mic_off.ico created")
