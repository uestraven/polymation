"""Brand typography and visual templates.

M0.3 turns the provisional brand values into a usable visual language: a
resolved font dependency (the three proposed families are vendored under
``fonts/``, licensed SIL OFL), a type scale derived from the output profile, a
set of card templates driven by :class:`~polymation.config.channel.ChannelBrand`,
and legibility rules that are checked rather than assumed.

This package intentionally re-exports nothing. ``branding.typography`` is
imported by ``rendering.text``, while ``branding.templates`` imports the
rendering layer; eager re-exports here would close that into an import cycle.
Import the submodules directly.
"""
