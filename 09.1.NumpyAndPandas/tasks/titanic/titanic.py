import typing as tp
import pandas as pd


def male_age(df: pd.DataFrame) -> float:
    """
    Return mean age of survived men, embarked in Southampton with fare > 30
    :param df: dataframe
    :return: mean age
    """
    return (
        df[df["Sex"].eq("male")]
        .loc[lambda x: x["Survived"].eq(1)]
        .loc[lambda x: x["Embarked"].eq("S")]
        .loc[lambda x: x["Fare"].gt(30)]
        ["Age"]
        .dropna()
        .mean()
    )


def nan_columns(df: pd.DataFrame) -> tp.Iterable[str]:
    """
    Return list of columns containing nans
    :param df: dataframe
    :return: series of columns
    """
    return df.columns[df.isna().any()].tolist()


def class_distribution(df: pd.DataFrame) -> pd.Series:
    """
    Return Pclass distrubution
    :param df: dataframe
    :return: series with ratios
    """
    return (
        df["Pclass"]
        .value_counts(normalize=True)
        .sort_index()
    )


def families_count(df: pd.DataFrame, k: int) -> int:
    """
    Compute number of families with more than k members
    :param df: dataframe,
    :param k: number of members,
    :return: number of families
    """
    return (
        df["Name"]
        .str.split(",", n=1)
        .str[0]
        .value_counts()
        .gt(k)
        .sum()
    )


def mean_price(df: pd.DataFrame, tickets: tp.Iterable[str]) -> float:
    """
    Return mean price for specific tickets list
    :param df: dataframe,
    :param tickets: list of tickets,
    :return: mean fare for this tickets
    """
    ticket_list = list(tickets)
    fares = df[df["Ticket"].isin(ticket_list)]["Fare"].mean()
    return float(fares)


def max_size_group(df: pd.DataFrame, columns: list[str]) -> tp.Iterable[tp.Any]:
    """
    For given set of columns compute most common combination of values of these columns
    :param df: dataframe,
    :param columns: columns for grouping,
    :return: list of most common combination
    """
    idx = df[columns].value_counts().idxmax()
    return idx if isinstance(idx, tuple) else (idx,)

def is_lucky(ticket: str) -> bool:
    """
    Docstring
    """
    if not ticket.isdigit():
        return False
    if len(ticket) % 2 != 0:
        return False

    mid = len(ticket) // 2
    first = sum(int(c) for c in ticket[:mid])
    second = sum(int(c) for c in ticket[mid:])
    return first == second

def dead_lucky(df: pd.DataFrame) -> float:
    """
    Compute dead ratio of passengers with lucky tickets.
    A ticket is considered lucky when it contains an even number of digits in it
    and the sum of the first half of digits equals the sum of the second part of digits
    ex:
    lucky: 123222, 2671, 935755
    not lucky: 123456, 62869, 568290
    :param df: dataframe,
    :return: ratio of dead lucky passengers
    """
    lucky_mask = df["Ticket"].apply(is_lucky)
    lucky_df = df.loc[lucky_mask]

    if lucky_df.empty:
        return 0.0

    survived_series = lucky_df.loc[:, "Survived"]
    dead_ratio = (survived_series == 0).mean()
    return float(dead_ratio)
