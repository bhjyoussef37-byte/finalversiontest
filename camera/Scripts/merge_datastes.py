import os
import shutil

def merge_datasets(src_folders, dest_folder):
    # Standard YOLO structure
    subdirs = ['train/images', 'train/labels', 'valid/images', 'valid/labels']
    for subdir in subdirs:
        os.makedirs(os.path.join(dest_folder, subdir), exist_ok=True)

    for prefix, root_path in src_folders.items():
        print(f"Merging {prefix} dataset from {root_path}...")
        
        for split in ['train', 'valid']:
            img_src = os.path.join(root_path, split, 'images')
            lbl_src = os.path.join(root_path, split, 'labels')
            
            if not os.path.exists(img_src):
                continue

            for file in os.listdir(img_src):
                # New filename with prefix
                new_name = f"{prefix}_{file}"
                
                # Copy Image
                shutil.copy2(os.path.join(img_src, file), 
                             os.path.join(dest_folder, split, 'images', new_name))
                
                # Copy matching Label
                label_name = os.path.splitext(file)[0] + '.txt'
                if os.path.exists(os.path.join(lbl_src, label_name)):
                    new_label_name = f"{prefix}_{label_name}"
                    shutil.copy2(os.path.join(lbl_src, label_name), 
                                 os.path.join(dest_folder, split, 'labels', new_label_name))

    print(f"✅ Success! Combined dataset created at: {dest_folder}")

# Define your sources based on your folder structure
data_sources = {
    'eu': r'C:\Users\bouai\Desktop\europe_plates',
    'mo': r'C:\Users\bouai\Desktop\morocco_plates'
}

merge_datasets(data_sources, 'combined_dataset')