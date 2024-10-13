from processor import process
from common.load_data import load_dataframe


def main():
    _, serie_df = load_dataframe()
    process(serie_df, 21, 400, 20)


if __name__ == "__main__":
    main()
