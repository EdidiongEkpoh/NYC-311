from PIL import Image

names = ["overview", "geography", "seasonality", "backlog"]
tabs = [Image.open(f"docs/img/{n}.png").convert("RGB").resize((1280, 720)) for n in names]
gap = 16                                           # thin dark gap between tabs
grid = Image.new("RGB", (2 * 1280 + gap, 2 * 720 + gap), "#0B1220")
for i, im in enumerate(tabs):
    grid.paste(im, ((i % 2) * (1280 + gap), (i // 2) * (720 + gap)))
grid.thumbnail((1600, 1600))                       # keeps the README image small
grid.save("docs/img/tabs.png")
