from processor import process
from common.load_data import load_dataframe
from matplotlib import pyplot as plt

def main():
    _, serie_df = load_dataframe()
    process(serie_df, 21, 400, 20)
    plt.waitforbuttonpress()


if __name__ == "__main__":
    main()
