import cv2
import numpy as np
import os
from ultralytics import YOLO

# Load your Phase 1 OBB model
obb_model = YOLO("best_plate_obb.pt")

def order_points(pts):
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect

def warp_image_and_labels(image_path, label_path, output_img_path, output_lbl_path):
    img = cv2.imread(image_path)
    if img is None: return False
    
    img_h, img_w = img.shape[:2]

    # --- THE FIX ---
    # conf=0.15 forces the model to accept plates even without the car context
    results = obb_model.predict(img, conf=0.15, verbose=False)
    
    if results[0].obb is None or len(results[0].obb) == 0:
        return False # Still skip if it truly sees nothing

    pts = results[0].obb.xyxyxyxy[0].cpu().numpy()
    rect = order_points(pts)
    
    dst_w, dst_h = 520, 110
    dst = np.array([[0, 0], [dst_w - 1, 0], [dst_w - 1, dst_h - 1], [0, dst_h - 1]], dtype="float32")

    M = cv2.getPerspectiveTransform(rect, dst)
    warped_img = cv2.warpPerspective(img, M, (dst_w, dst_h))

    warped_labels = []
    if os.path.exists(label_path):
        with open(label_path, 'r') as f:
            lines = f.readlines()
            
        for line in lines:
            data = line.strip().split()
            if len(data) < 5: continue
            cls = data[0]
            xc, yc, w, h = map(float, data[1:])
            
            x1, y1 = (xc - w/2) * img_w, (yc - h/2) * img_h
            x2, y2 = (xc + w/2) * img_w, (yc + h/2) * img_h
            box_pts = np.array([[[x1, y1], [x2, y1], [x2, y2], [x1, y2]]], dtype="float32")
            
            transformed_pts = cv2.perspectiveTransform(box_pts, M)
            
            new_x_min = np.clip(np.min(transformed_pts[0, :, 0]), 0, dst_w)
            new_x_max = np.clip(np.max(transformed_pts[0, :, 0]), 0, dst_w)
            new_y_min = np.clip(np.min(transformed_pts[0, :, 1]), 0, dst_h)
            new_y_max = np.clip(np.max(transformed_pts[0, :, 1]), 0, dst_h)
            
            new_w = (new_x_max - new_x_min) / dst_w
            new_h = (new_y_max - new_y_min) / dst_h
            new_xc = new_x_min / dst_w + new_w / 2
            new_yc = new_y_min / dst_h + new_h / 2
            
            warped_labels.append(f"{cls} {new_xc:.6f} {new_yc:.6f} {new_w:.6f} {new_h:.6f}\n")

    cv2.imwrite(output_img_path, warped_img)
    with open(output_lbl_path, 'w') as f:
        f.writelines(warped_labels)
        
    return True

def process_dataset(source_folder):
    img_dir = os.path.join(source_folder, 'images')
    lbl_dir = os.path.join(source_folder, 'labels')
    
    if not os.path.exists(img_dir) or not os.path.exists(lbl_dir):
        print("Error: Could not find 'images' or 'labels' folder.")
        return

    # THE FIX: Strict exclusion of files starting with 'flat_' right at the start
    images = [f for f in os.listdir(img_dir) if f.lower().endswith(('.jpg', '.jpeg', '.png')) and not f.startswith('flat_')]
    
    print(f"Found {len(images)} unflattened images. Firing up the warp engine...")
    
    success_count = 0
    for filename in images:
        img_path = os.path.join(img_dir, filename)
        lbl_path = os.path.join(lbl_dir, os.path.splitext(filename)[0] + '.txt')
        
        out_img = os.path.join(img_dir, f"flat_{filename}")
        out_lbl = os.path.join(lbl_dir, f"flat_{os.path.splitext(filename)[0]}.txt")
            
        if warp_image_and_labels(img_path, lbl_path, out_img, out_lbl):
            success_count += 1
            
            # THE FIX: Print every 10 images
            if success_count % 10 == 0:
                print(f"⚙️ Progress: Successfully flattened {success_count} plates...")
            
    print(f"✅ Operation Complete: Successfully flattened {success_count}/{len(images)} plates.")

if __name__ == '__main__':
    # Make sure this points to your specific dataset folder
    TARGET_DATASET = r"datasets\moroccan_ocr\train" 
    process_dataset(TARGET_DATASET)