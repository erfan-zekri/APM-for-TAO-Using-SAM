from common.all_enums import EyeSide

class Eye:
    def __init__(self, circle, mask, eye_side: EyeSide, is_circle) -> None:
        self.circle = circle
        self.mask = mask
        self.eye_side = eye_side
        self.is_circle = is_circle