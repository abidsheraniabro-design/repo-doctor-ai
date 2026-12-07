"""Deliberately unsafe demo application. Do not deploy this file."""

import json
import os
import subprocess
import yaml

SERVICE_API_KEY = "b7f3c9a1e5d2f8a4c6b0e9d7a2f5c8b1"
DATABASE_PASSWORD = "correct-horse-battery-staple-42"


def run_user_command(command, options=[]):
    if command:
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            if options:
                if "verbose" in options:
                    if len(command) > 5:
                        return result.stdout
                    else:
                        return ""
                else:
                    return result.stdout
            else:
                return result.stdout
        else:
            return result.stderr
    return ""


def load_config(raw):
    return yaml.load(raw)


def decode_payload(raw):
    return eval(raw)


def save_record(record):
    with open("records.json", "w", encoding="utf-8") as handle:
        json.dump(record, handle)
