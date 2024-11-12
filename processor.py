from matplotlib import pyplot as plt
import numpy as np

from common.utils import (
    get_img_arr,
    apply_window_level,
    regular_threshold,
    canny_threshold,
    mark_bones,
    good_slice,
    filter_eye_region,
    adaptive_threshold,
    detect_circles,
    order_left_right_eyes,
    far_low_point,
    point_line_distance,
    check_circles,
    is_circle,
)
from common.segmentation import (
    sam_segment_auto,
    sam_segment_manual_point,
    sam_segment_manual_points_rectangle,
)
from common.functions import point_line_distance_show
from common.classes import Eye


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


def process(serie_df, slider_idx_images, slider_idx_win_width, slider_idx_win_level):
    img_path = serie_df.iloc[slider_idx_images]["Path"]
    img_view = serie_df.iloc[slider_idx_images]["View"]
    img = get_img_arr(img_path)

    fig, axs = plt.subplots(8, 2, figsize=(20, 90))

    # Original image
    img = apply_window_level(img, slider_idx_win_width, slider_idx_win_level)
    axs[0, 0].imshow(img, cmap="gray")
    axs[0, 0].set_title(f"{img_view} | {serie_df['Group'].iloc[0]}")

    # Applying regular threshold
    regular_thresh = regular_threshold(img)
    axs[0, 1].imshow(regular_thresh, cmap="gray")
    axs[0, 1].set_title("Regular Threshold")

    # Applying canny threshold
    canny_thresh = canny_threshold(img)
    axs[1, 0].imshow(canny_thresh, cmap="gray")
    axs[1, 0].set_title("Canny Threshold")

    # Drawing bone lines
    img_draw, eval_dict_regular = mark_bones(regular_thresh, img, "green", True)
    img_draw, eval_dict_canny = mark_bones(
        canny_thresh, img_draw, "red", True, bone=eval_dict_regular["points"][0]
    )
    ok, area_ratio = good_slice(eval_dict_regular, eval_dict_canny)
    axs[1, 1].imshow(img_draw, cmap="gray")
    axs[1, 1].set_title(
        f"{'Good Slice' if ok else 'Bad Slice'} | Area Ratio: {area_ratio : 0.2f}",
        fontsize=9,
    )

    # Filter all eye region
    eye_region = filter_eye_region(eval_dict_regular, eval_dict_canny, img)
    axs[2, 0].imshow(eye_region, cmap="gray")
    axs[2, 0].set_title("Eye Region")

    # Circle Detection
    circle_img, circles = detect_circles(eye_region, eye_region)
    axs[3, 0].imshow(circle_img, cmap="gray")
    axs[3, 0].set_title("Circle Detection")

    # Check circles
    circles: list[Eye] = check_circles(eye_region, circles)

    # Check masks
    for circle in circles:
        is_circle_, _ = is_circle(circle.mask, threshold=0.8)
        circle.set_is_circle(is_circle_)

    if ok:
        # Applying Adaptive threshold
        adaptive_thresh = adaptive_threshold(img)
        axs[2, 1].imshow(adaptive_thresh, cmap="gray")
        axs[2, 1].set_title("Adaptive")

        # if circles is None:

        # Order Circles to First: Left, Second: Right
        circles = order_left_right_eyes(circles)

        # SAM (Auto)
        sam_segment_auto(eye_region, axs[3, 1])

        # SAM (Manual-Point) Left
        input_points_left = np.array(
            [[center_x, center_y] for center_x, center_y, _ in [circles[0, 0]]]
        )
        input_labels_left = np.array([1 for i, (_, _, _) in enumerate([circles[0, 0]])])
        left_eye_masks, left_eye_scores = sam_segment_manual_point(
            eye_region, input_points_left, input_labels_left, axs[4, 0]
        )

        # SAM (Manual-Point) Right
        input_points_right = np.array(
            [[center_x, center_y] for center_x, center_y, _ in [circles[0, 1]]]
        )
        input_labels_right = np.array(
            [1 for i, (_, _, _) in enumerate([circles[0, 1]])]
        )
        right_eye_masks, righ_eye_scores = sam_segment_manual_point(
            eye_region, input_points_right, input_labels_right, axs[4, 1]
        )

        # draw far low point of left eye
        left_eye_far_low_x, left_eye_far_low_y = far_low_point(left_eye_masks[0])
        axs[4, 0].scatter(left_eye_far_low_x, left_eye_far_low_y, c="red")
        # draw far low point of right eye
        right_eye_far_low_x, right_eye_far_low_y = far_low_point(right_eye_masks[0])
        axs[4, 1].scatter(right_eye_far_low_x, right_eye_far_low_y, c="red")

        horizontal_point1 = eval_dict_regular["points"][1]
        horizontal_point2 = eval_dict_regular["points"][2]

        # Distance between left eye point and line
        left_eye_point_distance = point_line_distance_show(
            img_draw,
            horizontal_point1,
            horizontal_point2,
            left_eye_far_low_x,
            left_eye_far_low_y,
            left_eye_masks[0],
            axs[5, 0],
            "Left",
        )

        # Distance between right eye point and line
        right_eye_point_distance = point_line_distance_show(
            img_draw,
            horizontal_point1,
            horizontal_point2,
            right_eye_far_low_x,
            right_eye_far_low_y,
            right_eye_masks[0],
            axs[5, 1],
            "Right",
        )

        # SAM (Manual-Rectangle) Left
        center_x, center_y, radius = circles[0, 0]
        input_box_left = np.array(
            [center_x - radius, center_y - radius, center_x + radius, center_y + radius]
        )  # xyxy
        sam_segment_manual_points_rectangle(
            eye_region, None, None, input_box_left, axs[6, 0]
        )

        # SAM (Manual-Rectangle) Right
        center_x, center_y, radius = circles[0, 1]
        input_box_right = np.array(
            [center_x - radius, center_y - radius, center_x + radius, center_y + radius]
        )
        sam_segment_manual_points_rectangle(
            eye_region, None, None, input_box_right, axs[6, 1]
        )

        # Sam (Manual-Point-Rectangle) Left
        sam_segment_manual_points_rectangle(
            eye_region, input_points_left, input_labels_left, input_box_left, axs[7, 0]
        )

        # Sam (Manual-Point-Rectangle) Right
        sam_segment_manual_points_rectangle(
            eye_region,
            input_points_right,
            input_labels_right,
            input_box_right,
            axs[7, 1],
        )
    else:
        axs[2, 0].remove()
        axs[2, 1].remove()
        axs[3, 0].remove()
        axs[3, 1].remove()
        axs[4, 0].remove()
        axs[4, 1].remove()
        axs[5, 0].remove()
        axs[5, 1].remove()
        axs[6, 0].remove()
        axs[6, 1].remove()
        axs[7, 0].remove()
        axs[7, 1].remove()

    plt.show()

    return (
        left_eye_masks,
        left_eye_scores,
        right_eye_masks,
        righ_eye_scores,
        eval_dict_regular,
    )
