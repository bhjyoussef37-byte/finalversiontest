from ultralytics import YOLO

def train_ocr_rtx4050():
    model = YOLO('yolo26n.pt')

    print("🚀 Initializing Ada Lovelace (RTX 4050) OCR Training...")

    results = model.train(
        data='moroccan_ocr/data.yaml', 
        epochs=120,             
        
        # --- CRITICAL FIXES FOR LOCALIZATION & OVERFITTING ---
        imgsz=640,              # Increased from 320 to 640. Characters are tiny; 640 provides the resolution needed for tight, accurate bounding boxes.
        rect=False,             # Must be False when using Mosaic.
        
        # --- RTX 4050 SPECIFIC OPTIMIZATIONS ---
        batch=16,               # Reverted to 16. batch=32 with imgsz=640 causes CUDA OutOfMemoryError on 6GB VRAM.
        cache=False,            # Disabled RAM cache as it causes multiprocessing to freeze on Windows.
        amp=True,               # Automatic Mixed Precision for speed.
        workers=8,              # Increased CPU threads to feed the GPU faster.
        device=0,               # Use GPU 0.
        
        optimizer='AdamW',      
        
        # --- AUGMENTATIONS (THE SECRET SAUCE) ---
        # We need these to prevent the massive overfitting you experienced.
        mosaic=1.0,             # ENABLED: Crucial for YOLO to learn context and generalize bounding boxes.
        mixup=0.1,              # Slight mixup helps with generalization.
        
        # --- SHUTTING DOWN HARMFUL AUGMENTATIONS (FOR OCR) ---
        perspective=0.0,        # Keep perspective flat (you already warped the dataset).
        flipud=0.0,             # Never flip letters upside down!
        fliplr=0.0,             # Never flip letters backwards!
        
        # --- KEEPING HELPFUL AUGMENTATIONS ---
        degrees=2.0,            # Slight rotation is good.
        translate=0.1,          # Slight translation helps the model not memorize positions.
        scale=0.5,              # Scaling helps detect characters at different distances.
        hsv_v=0.4,              # Lighting variations.
        
        cos_lr=True,            
        name='yolo26n_ocr_4050_v2' # Changed name to v2 so you don't overwrite the old run.
    )

    print("✅ Training Complete! The 4050 has finished compiling the weights.")

if __name__ == '__main__':
    train_ocr_rtx4050()