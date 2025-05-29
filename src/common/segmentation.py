import os

import cv2
import numpy as np
from matplotlib import pyplot as plt
from segment_anything import sam_model_registry, SamAutomaticMaskGenerator, SamPredictor


def load_model():
    sam_checkpoint = os.getenv("MODEL_PATH")
    if not sam_checkpoint:
        raise ValueError(
            "SAM model checkpoint path is not set in environment variable 'MODEL_PATH'."
        )

    model_type = "vit_h"
    device = "cuda"

    sam = sam_model_registry[model_type](checkpoint=sam_checkpoint)
    sam.to(device=device)

    return sam


sam = load_model()
mask_generator = SamAutomaticMaskGenerator(sam)
predictor = SamPredictor(sam)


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


def sam_segment_manual_point(img, points: np.array, labels: np.array, ax=None):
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
            ax.set_title(f"SAM (Manual-Point)-> Mask {i + 1}, Score: {score:.3f}")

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
