import typing as tp


def revert(dct: tp.Mapping[str, str]) -> dict[str, list[str]]:
    """
    :param dct: dictionary to revert in format {key: value}
    :return: reverted dictionary {value: [key1, key2, key3]}
    """

    dct_ = {}
    for key in list(dct.keys()):
        if (dct[key] not in dct_):
            dct_[dct[key]] = [key]
        else:
            dct_[dct[key]] += [key]
    return dct_
