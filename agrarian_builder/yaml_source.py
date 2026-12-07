"""Read safe YAML mappings and leave schema validation to their callers."""

import yaml


class SourceError(ValueError):
    """Authored structure, answers or metadata violate the source contract.

    Messages carry file, subsection, exercise and item context when available,
    so a failed build identifies the authoring boundary that needs attention.
    """


class _UniqueSafeLoader(yaml.SafeLoader):
    """Keep SafeLoader's restricted types and reject silently overwritten keys."""


def _unique_mapping(loader: _UniqueSafeLoader, node: yaml.MappingNode) -> dict[object, object]:
    """Reject duplicate YAML fields before a later value can hide an earlier one."""
    result: dict[object, object] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        try:
            duplicate = key in result
        except TypeError as error:
            raise yaml.constructor.ConstructorError(
                None,
                None,
                "mapping keys must be scalar",
                key_node.start_mark,
            ) from error
        if duplicate:
            raise yaml.constructor.ConstructorError(
                None,
                None,
                f"duplicate YAML key {key!r}",
                key_node.start_mark,
            )
        result[key] = loader.construct_object(value_node)
    return result


_UniqueSafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _unique_mapping,
)


def yaml_mapping(source: str, context: str) -> dict[str, object]:
    """Read one safe YAML mapping and reject duplicate keys.

    Parameters
    ----------
    source
        YAML text to read.
    context
        Source location or authoring scope to include in a diagnostic.

    Returns
    -------
    dict of str to object
        Loaded mapping, ready for the caller's field validation.

    Raises
    ------
    SourceError
        The source is malformed, unsafe, duplicated or a non-mapping value.
    """
    try:
        value = yaml.load(source, Loader=_UniqueSafeLoader)
    except yaml.YAMLError as error:
        raise SourceError(f"{context}: malformed YAML: {error}") from error
    if not isinstance(value, dict):
        raise SourceError(f"{context}: YAML must be a mapping")
    return value
