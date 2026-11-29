from PIL import Image, ImageDraw
def spoon(path, size=256, bg=(245, 115, 40, 255)):
    im = Image.new("RGBA", (size, size), bg); d = ImageDraw.Draw(im)
    d.ellipse([88, 30, 168, 130], fill=(255, 255, 255, 255))
    d.rounded_rectangle([118, 115, 138, 230], 10, fill=(255, 255, 255, 255))
    im.rotate(-25, resample=Image.BICUBIC, fillcolor=bg).convert("RGB").save(path)
