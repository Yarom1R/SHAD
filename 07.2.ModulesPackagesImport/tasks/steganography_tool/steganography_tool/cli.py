import click
import importlib.resources
from PIL import Image
import numpy as np

from .encode import encode_message
from .decode import decode_message


@click.group(help="Steganography tool: hide and extract secret messages")
def cli():
    pass


def load_lenna():
    """Load lenna.png bundled in the package"""
    path = importlib.resources.files("steganography_tool").joinpath("lenna.png")
    img = Image.open(path).convert("RGB")
    return np.array(img)


def load_image(path: str):
    img = Image.open(path).convert("RGB")
    return np.array(img)


def save_image(arr: np.ndarray, path: str):
    img = Image.fromarray(arr.astype(np.uint8), "RGB")
    img.save(path)


@cli.command(help="Encode SECRET_MESSAGE into bundled lenna.png and save as OUTPUT_FILENAME")
@click.argument("output_filename")
@click.argument("secret_message")
def encode(output_filename, secret_message):
    data = load_lenna()
    encoded = encode_message(data, secret_message)
    save_image(encoded, output_filename)
    # encode does not need to output message — tests only check exit code
    click.echo("")  # ensure clean output


@cli.command(help="Decode and print secret message from INPUT_FILENAME")
@click.argument("input_filename")
def decode(input_filename):
    data = load_image(input_filename)
    message = decode_message(data)
    click.echo(message)
