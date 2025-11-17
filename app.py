from flask import Flask, render_template, request, send_from_directory
import os
import zipfile
import io
from pdf2image import convert_from_path
from PIL import Image
import cv2
import numpy as np
import math

app = Flask(__name__)
UPLOAD_FOLDER = 'uploads'
OUTPUT_FOLDER = 'outputs'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

def extract_qr_codes(zip_path):
    qr_dict = {}
    with zipfile.ZipFile(zip_path, 'r') as z:
        for filename in z.namelist():
            if filename.lower().endswith(('.png', '.jpg', '.jpeg')):
                qr_dict[filename] = z.read(filename)
    return qr_dict

def replace_dummy_qr_on_pdf(pdf_path, qr_codes, poppler_path=None):
    pages = convert_from_path(pdf_path, poppler_path=poppler_path)
    output_images = []
    for i, page_img in enumerate(pages):
        page_cv = cv2.cvtColor(np.array(page_img), cv2.COLOR_RGB2BGR)
        qr_detector = cv2.QRCodeDetector()
        data, bbox, rectified = qr_detector.detectAndDecode(page_cv)

        page_prefix = f"{i+1}_"
        qr_file = next((fname for fname in qr_codes.keys() if fname.startswith(page_prefix)), None)
        if bbox is not None and qr_file and len(bbox) > 0:
            # get bbox & expand box region to fill all box inside
            pts = bbox[0]
            x_min, y_min = int(min([p[0] for p in pts])), int(min([p[1] for p in pts]))
            x_max, y_max = int(max([p[0] for p in pts])), int(max([p[1] for p in pts]))
            width = x_max - x_min
            height = y_max - y_min

            # scale factor to occupy whole box inside (tune as needed; 1.15 is good for white margin usually)
            box_scale = 1.15
            cx = (x_min + x_max) / 2
            cy = (y_min + y_max) / 2
            width_exp = int(width * box_scale)
            height_exp = int(height * box_scale)
            x_exp = int(cx - width_exp / 2)
            y_exp = int(cy - height_exp / 2)

            qr_img_data = qr_codes[qr_file]
            qr_img = Image.open(io.BytesIO(qr_img_data)).convert("RGBA")
            qr_img = qr_img.crop(qr_img.getbbox())  # remove any border
            qr_img = qr_img.resize((width_exp, height_exp), Image.LANCZOS)
            page_img = page_img.convert("RGBA")
            page_img.paste(qr_img, (x_exp, y_exp), qr_img)

        output_images.append(page_img)

    output_pdf_path = os.path.join(OUTPUT_FOLDER, 'output.pdf')
    output_images[0].save(
        output_pdf_path, "PDF", resolution=100.0, save_all=True, append_images=output_images[1:]
    )
    return output_pdf_path

@app.route('/', methods=['GET', 'POST'])
def upload_files():
    download_link = None
    if request.method == 'POST':
        pdf = request.files['pdf_file']
        zip_file = request.files['zip_file']
        pdf_path = os.path.join(UPLOAD_FOLDER, pdf.filename)
        zip_path = os.path.join(UPLOAD_FOLDER, zip_file.filename)
        pdf.save(pdf_path)
        zip_file.save(zip_path)
        qr_codes = extract_qr_codes(zip_path)
        poppler_path = r'F:\certificate_qr_replace\Release-25.11.0-0\poppler-25.11.0\Library\bin'
        output_pdf_path = replace_dummy_qr_on_pdf(pdf_path, qr_codes, poppler_path=poppler_path)
        download_link = '/download/{}'.format(os.path.basename(output_pdf_path))
    return render_template('index.html', download_link=download_link)

@app.route('/download/<filename>')
def download_file(filename):
    return send_from_directory(OUTPUT_FOLDER, filename, as_attachment=True)

if __name__ == '__main__':
    app.run(debug=True)
