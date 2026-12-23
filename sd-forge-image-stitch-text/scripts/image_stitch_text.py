import os
import gradio as gr
from PIL import Image, ImageDraw, ImageFont
from modules import script_callbacks, shared

def find_default_font(font_size):
    """OSに応じたデフォルトフォント（日本語対応含む）を探す"""
    font_candidates = [
        # Windows
        "C:/Windows/Fonts/meiryo.ttc",
        "C:/Windows/Fonts/msgothic.ttc",
        "C:/Windows/Fonts/YuGothM.ttc",
        "C:/Windows/Fonts/arial.ttf",
        # Linux
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        # macOS
        "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for path in font_candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, font_size)
            except Exception:
                continue
    return ImageFont.load_default()

def stitch_and_draw_text(
    files,
    direction,
    align_mode,
    gap,
    bg_color,
    text,
    text_position,
    font_size,
    text_color,
    stroke_width,
    stroke_color,
    margin_y,
    custom_font_path
):
    if not files:
        return None, "画像がアップロードされていません。"

    images = []
    for f in files:
        try:
            # Gradioのバージョンによってオブジェクトまたはパス文字列で渡されるため対応
            path = f.name if hasattr(f, "name") else f
            img = Image.open(path).convert("RGBA")
            images.append(img)
        except Exception as e:
            return None, f"画像の読み込みに失敗しました: {e}"

    if not images:
        return None, "有効な画像がありません。"

    # 画像のリサイズ処理（高さを揃える / 幅を揃える）
    if direction == "横並び":
        target_h = images[0].height if align_mode == "1枚目に合わせる" else min(im.height for im in images)
        resized = []
        for im in images:
            if im.height != target_h:
                new_w = int(im.width * (target_h / im.height))
                im = im.resize((new_w, target_h), Image.Resampling.LANCZOS)
            resized.append(im)
        total_w = sum(im.width for im in resized) + gap * (len(resized) - 1)
        total_h = target_h
    else:  # 縦並び
        target_w = images[0].width if align_mode == "1枚目に合わせる" else min(im.width for im in images)
        resized = []
        for im in images:
            if im.width != target_w:
                new_h = int(im.height * (target_w / im.width))
                im = im.resize((target_w, new_h), Image.Resampling.LANCZOS)
            resized.append(im)
        total_w = target_w
        total_h = sum(im.height for im in resized) + gap * (len(resized) - 1)

    # キャンバス作成と貼り付け
    canvas = Image.new("RGBA", (total_w, total_h), bg_color)
    offset = 0
    for im in resized:
        if direction == "横並び":
            canvas.paste(im, (offset, 0), im)
            offset += im.width + gap
        else:
            canvas.paste(im, (0, offset), im)
            offset += im.height + gap

    # テキストの描画
    if text and text.strip():
        draw = ImageDraw.Draw(canvas)
        font = None
        if custom_font_path and os.path.exists(custom_font_path):
            try:
                font = ImageFont.truetype(custom_font_path, int(font_size))
            except Exception:
                font = find_default_font(int(font_size))
        else:
            font = find_default_font(int(font_size))

        # 複数行対応のバウンディングボックス計算
        bbox = draw.multiline_textbbox((0, 0), text, font=font, stroke_width=int(stroke_width))
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]

        x = (total_w - text_w) // 2
        if text_position == "上中央":
            y = int(margin_y)
        elif text_position == "下中央":
            y = total_h - text_h - int(margin_y) - bbox[1]
        else:  # 真ん中
            y = (total_h - text_h) // 2 - bbox[1]

        draw.multiline_text(
            (x, y),
            text,
            font=font,
            fill=text_color,
            align="center",
            stroke_width=int(stroke_width),
            stroke_fill=stroke_color
        )

    result_img = canvas.convert("RGB")
    return result_img, f"合成完了 ({result_img.width} x {result_img.height} px)"

def on_ui_tabs():
    with gr.Blocks(analytics_enabled=False) as ui_component:
        with gr.Row():
            with gr.Column(scale=1):
                input_files = gr.File(
                    label="参照画像をアップロード（複数選択可）",
                    file_count="multiple",
                    file_types=["image"]
                )
                with gr.Row():
                    direction = gr.Radio(["横並び", "縦並び"], value="横並び", label="配置方向")
                    align_mode = gr.Radio(["1枚目に合わせる", "最小サイズに合わせる"], value="1枚目に合わせる", label="サイズ揃え")
                with gr.Row():
                    gap = gr.Slider(0, 100, value=0, step=1, label="画像の間隔 (px)")
                    bg_color = gr.ColorPicker(value="#FFFFFF", label="背景色")

                gr.Markdown("### テキスト合成設定")
                text_input = gr.Textbox(label="合成するテキスト（改行可）", placeholder="ここに入力...", lines=2)
                text_position = gr.Radio(["上中央", "真ん中", "下中央"], value="下中央", label="テキスト位置")

                with gr.Row():
                    font_size = gr.Slider(10, 300, value=64, step=1, label="文字サイズ")
                    margin_y = gr.Slider(0, 300, value=30, step=1, label="上下の余白 (px)")

                with gr.Row():
                    text_color = gr.ColorPicker(value="#FFFFFF", label="文字色")
                    stroke_color = gr.ColorPicker(value="#000000", label="縁取りの色")
                    stroke_width = gr.Slider(0, 20, value=4, step=1, label="縁取りの太さ")

                custom_font_path = gr.Textbox(
                    label="カスタムフォントのパス（任意）",
                    placeholder="例: C:/Windows/Fonts/meiryo.ttc（空欄で自動選択）"
                )

                run_btn = gr.Button("合成を実行", variant="primary")

            with gr.Column(scale=1):
                output_image = gr.Image(label="合成結果（右クリックで保存可能）", type="pil", interactive=False)
                status_text = gr.Textbox(label="ステータス", interactive=False)

        run_btn.click(
            fn=stitch_and_draw_text,
            inputs=[
                input_files, direction, align_mode, gap, bg_color,
                text_input, text_position, font_size, text_color,
                stroke_width, stroke_color, margin_y, custom_font_path
            ],
            outputs=[output_image, status_text]
        )

    return [(ui_component, "Image Stitch & Text", "image_stitch_text_tab")]

script_callbacks.on_ui_tabs(on_ui_tabs)