"""Sprite sample for the café terraces: prompts and cost estimate. DRY RUN ONLY (no API calls).

Lists the 4 sample sprites (table with parasol, chair, two people), the prompt for each,
and the estimated cost for generating them. A paid run is NOT implemented yet; it needs the
owner's yes on the cost first.

Model: gemini-nano-banana-3 (the model the painted map was made with), 0.034 USD per 1K image,
per project note. Style reference: 3_style_reference.png from ../nanobanana-test/ (sibling of the repo,
the owner must supply it). Gemini key is not stored: owner exports GEMINI_API_KEY.

Run: python3 scripts/terraces/sprite_sample.py
"""
PRICE_PER_IMAGE_USD = 0.034      # gemini-nano-banana-3, 1K, per project note
MODEL = 'gemini-nano-banana-3'
STYLE_REF = '../nanobanana-test/3_style_reference.png'  # sibling of the repo
VARIANTS_PER_SPRITE = 2          # 2 tries each, pick the best
STYLE = ("in the style of the painted isometric map of Utrecht: watercolour and ink, soft earth "
         "palette, thin dark outlines, transparent background, orthographic-iso 3/4 view from above, "
         "no shadow on the ground, no text")

SPRITES = [
    ('table_parasol', 'a small round café table with a striped parasol, two empty chairs, seen from above at 35 degrees'),
    ('chair', 'a single wooden café chair, seen from above at 35 degrees'),
    ('person_standing', 'a person standing, about 1.7 m tall, seen from the front at 35 degrees, wearing a jacket'),
    ('person_seated', 'a person seated at a café table, seen from the front at 35 degrees'),
]

total_images = len(SPRITES) * VARIANTS_PER_SPRITE
print('Sample sprites:', len(SPRITES), '| variants each:', VARIANTS_PER_SPRITE)
print('Images to generate:', total_images)
print(f'Estimated cost: {total_images * PRICE_PER_IMAGE_USD:.2f} USD (unverified price)')
print()
for name, desc in SPRITES:
    print(f'[{name}]')
    print('  prompt:', f'{desc}, {STYLE}')
    print()
print('Model:', MODEL, '| style ref:', STYLE_REF)
print('No API call was made.')
