import argparse
from pathlib import Path

import torch
from diffusers import StableDiffusionXLPipeline
from PIL import Image
from transformers import CLIPVisionModelWithProjection

# 8 góc xoay chuẩn hoạt họa (cách nhau 45 độ)
TURNAROUND_ANGLES = [
    ("01_front", "front view, facing directly forward, 0 degrees"),
    ("02_front_right_3_4", "front-right three-quarter view, turned 45 degrees to the right"),
    ("03_right_profile", "right side profile view, facing strictly right, 90 degrees"),
    ("04_back_right_3_4", "back-right three-quarter view, seen from behind, 135 degrees"),
    ("05_back", "back view, facing strictly away from camera, 180 degrees"),
    ("06_back_left_3_4", "back-left three-quarter view, seen from behind, 225 degrees"),
    ("07_left_profile", "left side profile view, facing strictly left, 270 degrees"),
    ("08_front_left_3_4", "front-left three-quarter view, turned 315 degrees to the left"),
]


def load_pipeline(device: str):
    dtype = torch.float16 if device == "cuda" else torch.float32
    print(f"Đang tải model SDXL + IP-Adapter (thiết bị: {device.upper()})...")
    print("Lưu ý: Lần chạy đầu tiên sẽ tự tải model từ Hugging Face (khoảng ~7GB), không cần API key.")

    image_encoder = CLIPVisionModelWithProjection.from_pretrained(
        "h94/IP-Adapter",
        subfolder="models/image_encoder",
        torch_dtype=dtype,
    )

    pipe = StableDiffusionXLPipeline.from_pretrained(
        "stabilityai/stable-diffusion-xl-base-1.0",
        image_encoder=image_encoder,
        torch_dtype=dtype,
        use_safetensors=True,
    )

    # Tải IP-Adapter để giữ nguyên tạo hình nhân vật từ ảnh gốc
    pipe.load_ip_adapter(
        "h94/IP-Adapter",
        subfolder="sdxl_models",
        weight_name="ip-adapter-plus_sdxl_vit-h.safetensors",
    )
    pipe.set_ip_adapter_scale(0.65)

    if device == "cuda":
        # Tối ưu VRAM cho các card đồ họa 8GB - 12GB
        pipe.enable_model_cpu_offload()
    else:
        pipe.to("cpu")

    return pipe


def create_turnaround_sheet(images: list[Image.Image], output_path: Path, cols: int = 4) -> None:
    """Ghép 8 ảnh thành 1 bảng Turnaround Sheet (4 cột x 2 hàng)."""
    if not images:
        return

    w, h = images[0].size
    rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGB", (w * cols, h * rows), (255, 255, 255))

    for idx, img in enumerate(images):
        resized = img.resize((w, h), Image.Resampling.LANCZOS)
        row, col = divmod(idx, cols)
        sheet.paste(resized, (col * w, row * h))

    sheet.save(output_path)
    print(f"[OK] Đã tạo bảng tổng hợp: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Tạo 8 ảnh Character Turnaround miễn phí (offline, không cần API key).")
    parser.add_argument("input_image", type=str, help="Đường dẫn ảnh nhân vật đầu vào (.png, .jpg)")
    parser.add_argument("-o", "--output_dir", type=str, default="output_turnaround", help="Thư mục lưu kết quả")
    parser.add_argument("--pose", type=str, default="A-pose", help="Tư thế chuẩn (VD: 'A-pose' hoặc 'T-pose')")
    parser.add_argument("--steps", type=int, default=25, help="Số bước tạo ảnh (20-30 là cân bằng giữa đẹp và nhanh)")
    parser.add_argument("--seed", type=int, default=42, help="Seed cố định để các góc đồng nhất hơn")
    args = parser.parse_args()

    input_path = Path(args.input_image)
    if not input_path.exists():
        raise FileNotFoundError(f"Không tìm thấy ảnh đầu vào: {input_path}")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    pipe = load_pipeline(device)

    ref_image = Image.open(input_path).convert("RGB")
    negative_prompt = (
        "blurry, deformed, extra limbs, missing limbs, cropped, out of frame, "
        "multiple characters, complex background, shadows, text, watermark, signature"
    )

    generated_images = []
    print(f"\nBắt đầu tạo 8 góc xoay cho '{input_path.name}'...\n")

    for name, angle_desc in TURNAROUND_ANGLES:
        print(f"-> Đang render góc: {name} ...")
        prompt = (
            f"character turnaround sheet, {angle_desc}, full body standing in neutral {args.pose}, "
            f"consistent proportions, clean animation art style, flat even lighting, pure solid white background"
        )

        generator = torch.Generator(device=device).manual_seed(args.seed)

        result = pipe(
            prompt=prompt,
            negative_prompt=negative_prompt,
            ip_adapter_image=ref_image,
            num_inference_steps=args.steps,
            guidance_scale=7.0,
            width=768,
            height=1024,
            generator=generator,
        ).images[0]

        save_path = output_dir / f"{name}.png"
        result.save(save_path)
        generated_images.append(result)
        print(f"   [OK] Đã lưu: {save_path}")

    create_turnaround_sheet(generated_images, output_dir / "turnaround_sheet_4x2.png", cols=4)
    print("\nHoàn tất!")


if __name__ == "__main__":
    main()

# pip install torch diffusers transformers accelerate pillow safetensors

# Cách chạy
# python character_turnaround_free.py nhan_vat.png -o ket_qua --pose "A-pose"
