from common.all_enums import EyeSide


class Eye:
    def __init__(self, circle, masks, confidences, eye_side: EyeSide, is_circle) -> None:
        self.circle = circle
        self.masks = masks
        self.confidences = confidences
        self.eye_side = eye_side
        self.is_circle = is_circle

        self.title = "Right" if eye_side == EyeSide.RIGHT else "Left"
        self.mask_areas = [mask.sum() for mask in masks]
        
        self.distance = None
        
