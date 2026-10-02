from revarq.adapters.storage.codecs.codec import Codec
from revarq.adapters.storage.codecs.text_codec import TextCodec


def test_text_round_trips_unchanged() -> None:
    codec: Codec[str] = TextCodec()

    assert codec.encode("v2.31.0") == "v2.31.0"
    assert codec.decode("v2.31.0") == "v2.31.0"
