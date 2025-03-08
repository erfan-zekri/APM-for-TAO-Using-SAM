import ipywidgets as widgets
from ipywidgets import Output


class Slider:
    def __init__(self) -> None:
        pass

    def start(self, all_pts, pt_gps, serie_df):
        self.all_pts = all_pts
        self.pt_gps = pt_gps

        self.sliders = {
            "Patient": [0, (0, len(all_pts) - 1, 1)],
            "Serie": [0, (0, len(pt_gps) - 1, 1)],
            "Images": [0, (0, len(serie_df) - 1, 1)],
            "Win Width": [400, (100, 500, 50)],
            "Win Level": [20, (10, 100, 10)],
        }

        self.sliders_idx = {}
        for k, v in self.sliders.items():
            self.sliders_idx[k] = widgets.IntSlider(
                value=v[0], min=v[1][0], max=v[1][1], step=v[1][2], description=k
            )

            if k == "Patient":
                self.out = Output()
        self.set_sliders_max(pt_gps, serie_df)

    def set_sliders_max(self, pt_gps, serie_df):
        self.sliders_idx["Serie"].max = len(pt_gps) - 1
        self.sliders_idx["Images"].max = len(serie_df) - 1

    def on_patient_change(self, change, sorted_df):
        with self.out:
            idx = change["new"]
            self.pt_df = sorted_df.loc[sorted_df["Patient ID"] == self.all_pts[idx]]
            self.pt_gps = self.pt_df.groupby(["Patient ID", "Series Number", "View"])
            serie_keys, serie_df = next(iter(self.pt_gps))

            self.set_sliders_max(self.pt_gps, serie_df)

    def on_serie_change(self, change):
        with self.out:
            idx = change["new"]
            serie_num = self.pt_df["Series Number"].unique()[idx]
            serie_df = self.pt_df.loc[
                self.pt_df["Series Number"] == serie_num
            ].sort_values(by="Instance Number")

            self.set_sliders_max(self.pt_gps, serie_df)
