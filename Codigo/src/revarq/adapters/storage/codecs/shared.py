"""Codecs com as regras de formato do contrato, definidos uma única vez."""

from typing import Final

from revarq.adapters.storage.codecs.datetime_codec import DateTimeCodec
from revarq.adapters.storage.codecs.decimal_codec import DecimalCodec
from revarq.adapters.storage.codecs.flag_codec import FlagCodec
from revarq.adapters.storage.codecs.integer_codec import IntegerCodec
from revarq.adapters.storage.codecs.string_value_codec import StringValueCodec
from revarq.adapters.storage.codecs.text_codec import TextCodec
from revarq.adapters.storage.codecs.text_list_codec import TextListCodec
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex

__all__ = [
    "FLAG",
    "HOURS",
    "INTEGER",
    "RATIO",
    "RELEASE_INDEX",
    "REPO_ID",
    "SHA",
    "TEXT",
    "TEXT_LIST",
    "UTC_DATETIME",
    "WINDOW_INDEX",
]

TEXT: Final = TextCodec()
INTEGER: Final = IntegerCodec()
RATIO: Final = DecimalCodec(places=4)
HOURS: Final = DecimalCodec(places=2)
UTC_DATETIME: Final = DateTimeCodec()
FLAG: Final = FlagCodec()
TEXT_LIST: Final = TextListCodec()
REPO_ID: Final = StringValueCodec(RepoId.parse)
SHA: Final = StringValueCodec(Sha)
RELEASE_INDEX: Final = StringValueCodec(ReleaseIndex.parse)
WINDOW_INDEX: Final = StringValueCodec(WindowIndex.parse)
