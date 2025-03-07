from common.eye import Eye


def point_line_distance_show(
    bone_image,
    horizontal_point1,
    horizontal_point2,
    eye: Eye,
    axs,
):
    axs.imshow(bone_image, cmap="gray")
    axs.imshow(eye.masks[0], cmap="jet", alpha=0.5)
    axs.scatter(eye.far_low_point[0], eye.far_low_point[1], c="red")
    axs.plot(
        [horizontal_point1[0], horizontal_point2[0]],
        [horizontal_point1[1], horizontal_point2[1]],
        marker="o",
        color="g",
        linestyle="-",
        linewidth=2,
    )
    axs.set_title(
        f"{eye.title} Eye Distance: {eye.pixel_distance} pixels, {eye.mm_distance} mm"
    )
