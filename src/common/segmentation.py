import os
from pathlib import Path

import cv2
import numpy as np
from matplotlib import pyplot as plt
from segment_anything import SamAutomaticMaskGenerator, SamPredictor, sam_model_registry

_model_type = "vit_h"
_device = "cuda"
_model_path: str | None = None

sam = None
mask_generator = None
predictor = None


def configure_segmentation(
    model_type: str = "vit_h",
    device: str = "cuda",
    model_path: str | Path | None = None,
) -> None:
    """Configure SAM parameters and reset cached model if settings changed."""
    global _model_type, _device, _model_path, sam, mask_generator, predictor

    resolved_path = str(model_path) if model_path is not None else None
    if (
        model_type != _model_type
        or device != _device
        or resolved_path != _model_path
    ):
        sam = None
        mask_generator = None
        predictor = None

    _model_type = model_type
    _device = device
    _model_path = resolved_path


def load_model(
    model_type: str | None = None,
    device: str | None = None,
    model_path: str | Path | None = None,
):
    """Load the Segment Anything model from configured path or MODEL_PATH env."""
    sam_checkpoint = (
        str(model_path)
        if model_path is not None
        else (_model_path or os.getenv("MODEL_PATH"))
    )
    if not sam_checkpoint:
        raise ValueError(
            "SAM model checkpoint path is not set in environment variable "
            "'MODEL_PATH'."
        )

    active_type = model_type or _model_type
    active_device = device or _device

    loaded_sam = sam_model_registry[active_type](checkpoint=sam_checkpoint)
    loaded_sam.to(device=active_device)
    return loaded_sam


def _ensure_initialized() -> None:
    global sam, mask_generator, predictor
    if sam is None:
        sam = load_model()
        mask_generator = SamAutomaticMaskGenerator(sam)
        predictor = SamPredictor(sam)


def show_anns(anns, ax):
    if len(anns) == 0:
        return
    sorted_anns = sorted(anns, key=(lambda x: x["area"]), reverse=True)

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
    _ensure_initialized()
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
    _ensure_initialized()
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
    _ensure_initialized()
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
    ax.set_title("SAM (Manual-Rectangle)")
