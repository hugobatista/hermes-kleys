"""Hermes Agent secret-source plugin backed by the kleys keyring vault."""

from .kleys_secret_source import KleysSecretSource


def register(ctx):
    ctx.register_secret_source(KleysSecretSource())
