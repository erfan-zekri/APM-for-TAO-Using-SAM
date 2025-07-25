import logging
import platform
import os

from matplotlib import pyplot as plt
from tqdm import tqdm

from common.load_data import get_all_image_paths, load_all_images
from common.utils import (
    get_img_arr,
    apply_window_level,
    regular_threshold,
    canny_threshold,
    mark_bones,
    good_slice,
    filter_eye_region,
    detect_circles,
    check_circles,
    process_dicom_images,
    get_pixel_spacing,
    eye_with_most_area,
)
from common.functions import point_line_distance_show
from common.eye import Eye, EyeSide


def pre_process(
    serie_df, slider_idx_images, slider_idx_win_width, slider_idx_win_level
):
    img_path = serie_df.iloc[slider_idx_images]["Path"]
    img = get_img_arr(img_path)

    # Original image
    img = apply_window_level(img, slider_idx_win_width, slider_idx_win_level)

    # Applying regular threshold
    regular_thresh = regular_threshold(img)

    # Applying canny threshold
    canny_thresh = canny_threshold(img)

    # Drawing bone lines
    img_draw, eval_dict_regular = mark_bones(regular_thresh, img, "green", True)
    img_draw, eval_dict_canny = mark_bones(
        canny_thresh, img_draw, "red", True, bone=eval_dict_regular["points"][0]
    )

    # Filter all eye region
    eye_region = filter_eye_region(eval_dict_regular, eval_dict_canny, img)

    # Circle Detection
    circle_img, circles = detect_circles(eye_region, eye_region)

    # Check circles
    circles: list[Eye] = check_circles(eye_region, circles)

    return circles


def do_pre_process(serie_df, slider_idx_win_width, slider_idx_win_level, counter):
    for i in range(counter):
        circles = pre_process(serie_df, i, slider_idx_win_width, slider_idx_win_level)


def apply_thresholds_and_mark_bones(img, window_width, window_level):
    img = apply_window_level(img, window_width, window_level)
    regular_thresh = regular_threshold(img)
    canny_thresh = canny_threshold(img)
    img_draw, eval_dict_regular = mark_bones(regular_thresh, img, "green", True)
    img_draw, eval_dict_canny = mark_bones(
        canny_thresh, img_draw, "red", True, bone=eval_dict_regular["points"][0]
    )

    return (
        img_draw,
        img,
        regular_thresh,
        canny_thresh,
        eval_dict_regular,
        eval_dict_canny,
    )


def analyze_eye_region(eval_dict_regular, eval_dict_canny, img):
    eye_region = filter_eye_region(eval_dict_regular, eval_dict_canny, img)
    circle_img, circles = detect_circles(eye_region, eye_region)
    eyes = check_circles(eye_region, circles)

    return eye_region, circle_img, eyes


def analyze_and_annotate_eyes(
    img_draw, eyes, eval_dict_regular, pixel_spacing, show=False, axs=None
):
    if not eyes:
        if show and axs:
            axs[3, 0].remove()
            axs[3, 1].remove()
        return eyes

    horizontal_point1 = eval_dict_regular["points"][1]
    horizontal_point2 = eval_dict_regular["points"][2]

    for idx, eye in enumerate(eyes):
        eye.calculate_distance(pixel_spacing, horizontal_point1, horizontal_point2)
        eye.create_image(img_draw, horizontal_point1, horizontal_point2)
        if show and axs:
            point_line_distance_show(
                img_draw, horizontal_point1, horizontal_point2, eye, axs[3, idx]
            )

    return eyes


def visualize(
    axs,
    serie_df,
    img_view,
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
    axs[0, 0].set_title(f"{img_view} | {serie_df['Group'].iloc[0]}")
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
    serie_df,
    slider_idx_images,
    window_width,
    window_level,
    pixel_spacing,
    show=False,
):
    img_path = serie_df.iloc[slider_idx_images]["Path"]
    img_view = serie_df.iloc[slider_idx_images]["View"]
    img = get_img_arr(img_path)

    axs = None
    if show:
        fig, axs = plt.subplots(4, 2, figsize=(20, 90))

    img_draw, img, regular_thresh, canny_thresh, eval_dict_regular, eval_dict_canny = (
        apply_thresholds_and_mark_bones(img, window_width, window_level)
    )

    ok, area_ratio = good_slice(eval_dict_regular, eval_dict_canny)

    eye_region, circle_img, eyes = analyze_eye_region(
        eval_dict_regular, eval_dict_canny, img
    )

    eyes = analyze_and_annotate_eyes(
        img_draw, eyes, eval_dict_regular, pixel_spacing, show=show, axs=axs
    )

    if show:
        visualize(
            axs,
            serie_df,
            img_view,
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


def process_case(path, show=False) -> tuple[Eye | None, Eye | None]:
    all_paths = get_all_image_paths(path)

    green_images, green_image_paths = process_dicom_images(path)

    if not green_images:
        logging.warning("No green images to display.")
        return 

    # Load images
    _, sorted_df = load_all_images(all_paths)

    # Filter the dataframe to include only the rows where the 'Path' is in 'green_image_paths'
    os_name = platform.system()

    if os_name == "Windows":
        green_image_paths = [os.path.normpath(path) for path in green_image_paths]
        sorted_df["Path"] = [os.path.normpath(path) for path in sorted_df["Path"]]

    serie_df = sorted_df[sorted_df["Path"].isin(green_image_paths)]

    slides_count = serie_df.shape[0]
    pixel_spacing = get_pixel_spacing(green_image_paths)
    all_eyes = []
    for i in tqdm(range(slides_count)):
        try:
            eyes, _ = process(serie_df, i, 400, 20, pixel_spacing, show)
            all_eyes.extend(eyes)
            if show:
                plt.waitforbuttonpress()
                plt.close()
        except Exception as e:
            logging.error(f"Failed to process slide {i}: {e}")

    best_left_eye = eye_with_most_area(all_eyes, EyeSide.LEFT)
    best_right_eye = eye_with_most_area(all_eyes, EyeSide.RIGHT)

    return best_left_eye, best_right_eye
