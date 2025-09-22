def find_value(nums: list[int] | range, value: int) -> bool:
    """
    Find value in sorted sequence
    :param nums: sequence of integers. Could be empty
    :param value: integer to find
    :return: True if value exists, False otherwise
    """
    l = 0
    r = len(nums)

    while r - l > 1:
        m = l + (r - l) // 2
        if nums[m] > value:
            r = m
        else:
            l = m
    
    if r > 0 and nums[l] == value:
        return True
    return False

print(find_value([], 6))