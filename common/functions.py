from common.utils import point_line_distance

def point_line_distance_show(bone_img, horizontal_point1, horizontal_point2, far_low_x, far_low_y, mask, show = False, axs = None, title = None):
    eye_point_distance = point_line_distance(
            horizontal_point1[0],
            horizontal_point1[1],
            horizontal_point2[0],
            horizontal_point2[1],
            far_low_x,
            far_low_y,
        )
    
    if show:
        axs.imshow(bone_img, cmap='gray')
        axs.imshow(mask, cmap="jet", alpha=0.5)
        axs.scatter(far_low_x, far_low_y, c="red")
        axs.plot(
            [horizontal_point1[0], horizontal_point2[0]],
            [horizontal_point1[1], horizontal_point2[1]],
            marker="o",
            color="g",
            linestyle="-",
            linewidth=2,
        )
        axs.set_title(f"{title} Eye Distance: {eye_point_distance} pixels")
    
    return eye_point_distance
