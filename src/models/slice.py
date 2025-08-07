from matplotlib import pyplot as plt

from common.utils import get_img_arr, good_slice
from processor import (
    analyze_eye_region,
    analyze_and_annotate_eyes,
    apply_thresholds_and_mark_bones,
)


class Slice:
    def __init__(self, img) -> None:
        self.img_path = img["Path"]
        self.img_view = img["View"]

    def _visualize(
        self,
        axs,
        group_name,
        img,
        regular_thresh,
        canny_thresh,
        img_draw,
        eye_region,
        circle_img,
        ok,
        area_ratio,
    ):
        axs[0, 0].imshow(img, cmap="gray")
        axs[0, 0].set_title(f"{self.img_view} | {group_name}")
        axs[0, 1].imshow(regular_thresh, cmap="gray")
        axs[0, 1].set_title("Regular Threshold")
        axs[1, 0].imshow(canny_thresh, cmap="gray")
        axs[1, 0].set_title("Canny Threshold")
        axs[1, 1].imshow(img_draw, cmap="gray")
        axs[1, 1].set_title(
            f"{'Good Slice' if ok else 'Bad Slice'} | Area Ratio: {area_ratio: 0.2f}",
            fontsize=9,
        )
        axs[2, 0].imshow(eye_region, cmap="gray")
        axs[2, 0].set_title("Eye Region")
        axs[2, 1].imshow(circle_img, cmap="gray")
        axs[2, 1].set_title("Circle Detection")
        plt.show()

    def process(
        self,
        window_width,
        window_level,
        pixel_spacing,
        show=False,
        group_name="",
    ):
        img = get_img_arr(self.img_path)

        axs = None
        if show:
            fig, axs = plt.subplots(4, 2, figsize=(20, 90))

        (
            img_draw,
            img,
            regular_thresh,
            canny_thresh,
            eval_dict_regular,
            eval_dict_canny,
        ) = apply_thresholds_and_mark_bones(img, window_width, window_level)

        ok, area_ratio = good_slice(eval_dict_regular, eval_dict_canny)

        eye_region, circle_img, eyes = analyze_eye_region(
            eval_dict_regular, eval_dict_canny, img
        )

        eyes = analyze_and_annotate_eyes(
            img_draw, eyes, eval_dict_regular, pixel_spacing, show=show, axs=axs
        )

        if show:
            self._visualize(
                axs,
                group_name,
                img,
                regular_thresh,
                canny_thresh,
                img_draw,
                eye_region,
                circle_img,
                ok,
                area_ratio,
            )

        return (
            eyes,
            eval_dict_regular,
        )
