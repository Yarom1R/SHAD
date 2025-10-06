def caesar_encrypt(text: str, n: int) -> str:
    """Encrypt message using caesar cipher

    :param message: message to encrypt
    :param n: shift
    :return: encrypted message
    """
    result = []

    for char in text:
        if char.isalpha():
            if char.isupper():
                base = ord('A')
            else:
                base = ord('a')
            shifted_char = chr((ord(char) - base + n) % 26 + base)
            result.append(shifted_char)
        else:
            result.append(char)

    return ''.join(result)
