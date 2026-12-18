def normalize_phone_number(value):
    return ''.join(character for character in value if character.isdigit())
