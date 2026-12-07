import os


def parse_value(value):
    if not value:
        return None
    if value == "0":
        return 0
    if value == "1":
        return 1
    if value == "yes":
        return True
    if value == "no":
        return False
    return value


def parse_other(value):
    if not value:
        return None
    if value == "0":
        return 0
    if value == "1":
        return 1
    if value == "yes":
        return True
    if value == "no":
        return False
    return value
