"""Entity types passed to Graphiti's add_episode(entity_types=...).

They cover the object kinds that occur in FactConsolidation relations (cities, countries, continents,
organizations, sports positions, creative works, languages, religions, sports, products). Without them,
Qwen3-8B follows the extraction prompt's "when in doubt, do NOT extract" rule and drops most objects,
so the fact (edge) is discarded. The same types must be used for every configuration we compare.
"""

from pydantic import BaseModel


class Person(BaseModel):
    """A specific named human being, real or fictional."""


class Location(BaseModel):
    """A named place: a city, region, country or continent."""


class Organization(BaseModel):
    """A named organization: a company, government, political party, university, club or broadcaster."""


class Role(BaseModel):
    """A position or occupation, e.g. a sports playing position (goalkeeper, wide receiver) or a job title."""


class CreativeWork(BaseModel):
    """A named book, album, song, film, TV show or fictional character."""


class Language(BaseModel):
    """A human language."""


class Religion(BaseModel):
    """A religion or religious denomination."""


class Sport(BaseModel):
    """A sport, e.g. association football, ice hockey, rugby union."""


class Product(BaseModel):
    """A named product, software, operating system or vehicle (e.g. an aircraft model)."""


ENTITY_TYPES = {
    'Person': Person,
    'Location': Location,
    'Organization': Organization,
    'Role': Role,
    'CreativeWork': CreativeWork,
    'Language': Language,
    'Religion': Religion,
    'Sport': Sport,
    'Product': Product,
}
