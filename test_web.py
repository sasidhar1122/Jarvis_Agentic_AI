from PIL import Image, ImageDraw, ImageFont

def edit_verification_image(input_path, output_path):
    # Load the original image
    try:
        img = Image.open(input_path)
    except FileNotFoundError:
        print(f"Error: Could not find the image at '{input_path}'. Please make sure the path is correct.")
        return

    # Create a drawing context
    draw = ImageDraw.Draw(img)

    # 1. Overlay a white block to cover "KAREDLA MURALI"
    # These coordinates are calibrated for standard screenshots based on the uploaded resolution.
    # Adjust bounding box if you use a differently scaled version.
    left, top, right, bottom = 490, 375, 930, 415
    draw.rectangle([left, top, right, bottom], fill="white")

    # 2. Add the new text
    new_text = "SARISA AVINASH"
    
    # Define color matching the dark grey/black serif-style font (RGB)
    text_color = (60, 60, 60) 

    # Attempt to load a standard serif font.
    # Note: If running on Windows/Mac/Linux, path to font files can differ.
    # 'times.ttf' (Times New Roman) or 'georgia.ttf' match the serif style well.
    try:
        font_path = "times.ttf" # Or "georgia.ttf", "LiberationSerif-Regular.ttf"
        font = ImageFont.truetype(font_path, 30) # Font size roughly 30px
    except IOError:
        # Fallback to system default if serif font files are missing
        print("Warning: Specific serif font not found. Using default. Text styling may vary.")
        font = ImageFont.load_default()

    # Draw the text at the position where the previous name started
    text_position = (495, 382)
    draw.text(text_position, new_text, fill=text_color, font=font)

    # Save the edit in lossless format (PNG) to keep it high quality
    img.save(output_path, "PNG")
    print(f"Saved the high-quality edited image to '{output_path}'")

# Run the edit
edit_verification_image("image_2.png", "high_quality_verified.png")