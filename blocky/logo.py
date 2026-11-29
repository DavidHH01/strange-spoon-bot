from PIL import Image, ImageDraw
def spoon(path, size=256):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse([88, 30, 168, 130], fill=(255, 255, 255, 255))
    d.rounded_rectangle([118, 115, 138, 230], 10, fill=(255, 255, 255, 255))
    im.rotate(-25, resample=Image.BICUBIC).save(path)
