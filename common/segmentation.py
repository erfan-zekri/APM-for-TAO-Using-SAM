import cv2
import numpy as np
from matplotlib import pyplot as plt
import torch
# from segment_anything import sam_model_registry, SamAutomaticMaskGenerator, SamPredictor
from sam2.build_sam import build_sam2
from sam2.sam2_image_predictor import SAM2ImagePredictor
from sam2.automatic_mask_generator import SAM2AutomaticMaskGenerator
from sam2.sam2_image_predictor import SAM2ImagePredictor

model_cfg = r"C:\Users\farza\Desktop\interactive-hough-circle-develop\interactive-hough-circle-develop\sam2-project\sam2\configs\sam2\sam2_hiera_l.yaml"
sam2_checkpoint = r"C:\Users\farza\Downloads\Compressed\sam2_hiera_large.pt"
# select the device for computation
if torch.cuda.is_available():
    device = torch.device("cuda")
elif torch.backends.mps.is_available():
    device = torch.device("mps")
else:
    device = torch.device("cpu")
print(f"using device: {device}")


sam2 = build_sam2(model_cfg, sam2_checkpoint, device=device, apply_postprocessing=False)



def load_model():

    model_type = "vit_h"

    if device.type == "cuda":
    # use bfloat16 for the entire notebook
        torch.autocast("cuda", dtype=torch.bfloat16).__enter__()
    # turn on tfloat32 for Ampere GPUs (https://pytorch.org/docs/stable/notes/cuda.html#tensorfloat-32-tf32-on-ampere-devices)
        if torch.cuda.get_device_properties(0).major >= 8:
            torch.backends.cuda.matmul.allow_tf32 = True
            torch.backends.cudnn.allow_tf32 = True
    elif device.type == "mps":
        print(
        "\nSupport for MPS devices is preliminary. SAM 2 is trained with CUDA and might "
        "give numerically different outputs and sometimes degraded performance on MPS. "
        "See e.g. https://github.com/pytorch/pytorch/issues/84936 for a discussion."
     )

    sam = build_sam2(model_cfg, sam2_checkpoint, device=device, apply_postprocessing=False)
    sam.to(device=device)

    return sam


sam2 = load_model()
predictor = SAM2ImagePredictor(sam2)

mask_generator = SAM2AutomaticMaskGenerator(sam2)



def show_anns(anns, ax):
    if len(anns) == 0:
        return
    sorted_anns = sorted(anns, key=(lambda x: x["area"]), reverse=True)
    # ax = plt.gca()
    # ax.set_autoscale_on(False)

    img = np.ones(
        (
            sorted_anns[0]["segmentation"].shape[0],
            sorted_anns[0]["segmentation"].shape[1],
            4,
        )
    )
    img[:, :, 3] = 0
    for ann in sorted_anns:
        m = ann["segmentation"]
        color_mask = np.concatenate([np.random.random(3), [0.35]])
        img[m] = color_mask
    ax.imshow(img)


def sam_segment_auto(input, ax):
    input = cv2.cvtColor(input, cv2.COLOR_GRAY2RGB)
    ax.imshow(input)
    masks = mask_generator.generate(input)
    show_anns(masks, ax)
    ax.set_title("SAM (Auto)")


def show_mask(mask, ax, random_color=False):
    if random_color:
        color = np.concatenate([np.random.random(3), np.array([0.6])], axis=0)
    else:
        color = np.array([30 / 255, 144 / 255, 255 / 255, 0.6])
    h, w = mask.shape[-2:]
    mask_image = mask.reshape(h, w, 1) * color.reshape(1, 1, -1)
    ax.imshow(mask_image)


def show_points(coords, labels, ax, marker_size=375):
    pos_points = coords[labels == 1]
    neg_points = coords[labels == 0]
    ax.scatter(
        pos_points[:, 0],
        pos_points[:, 1],
        color="green",
        marker="*",
        s=marker_size,
        edgecolor="white",
        linewidth=1.25,
    )
    ax.scatter(
        neg_points[:, 0],
        neg_points[:, 1],
        color="red",
        marker="*",
        s=marker_size,
        edgecolor="white",
        linewidth=1.25,
    )


def sam_segment_manual_point(img, points: np.array, labels: np.array, ax = None):
    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
    predictor.set_image(img)
    masks, scores, logits = predictor.predict(
        point_coords=points,
        point_labels=labels,
        multimask_output=True,
    )

    if ax is not None:
        for i, (mask, score) in enumerate(zip(masks[:1], scores[:1])):
            ax.imshow(img)
            show_mask(mask, ax)
            show_points(points, labels, ax)
            ax.set_title(f"SAM (Manual-Point)-> Mask {i+1}, Score: {score:.3f}")
        
    return masks, scores


def show_box(box, ax):
    x0, y0 = box[0], box[1]
    w, h = box[2] - box[0], box[3] - box[1]
    ax.add_patch(
        plt.Rectangle((x0, y0), w, h, edgecolor="green", facecolor=(0, 0, 0, 0), lw=2)
    )


def sam_segment_manual_points_rectangle(img, points, labels, boxes, ax):
    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
    predictor.set_image(img)
    masks, _, _ = predictor.predict(
        point_coords=points,
        point_labels=labels,
        box=boxes,
        multimask_output=False,
    )
    ax.imshow(img)
    show_mask(masks[0], ax)
    show_box(boxes, ax)
    if points is not None:
        show_points(points, labels, ax)
    ax.set_title(f"SAM (Manual-Rectangle)")
