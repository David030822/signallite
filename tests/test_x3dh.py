"""X3DH: a két fél ugyanazt a titkot kapja, és a hamis kulcscsomag megbukik."""
import pytest

from e2ee import primitives as p
from e2ee.x3dh import (IdentityKeys, OneTimePreKey, PreKeyBundle, SignedPreKey, X3DHError,
                       initiate, respond, safety_number, verify_bundle)


def make_bob(with_opk=True):
    identity = IdentityKeys.generate()
    spk = SignedPreKey.generate(identity, 1)
    opk = OneTimePreKey.generate(7) if with_opk else None
    bundle = PreKeyBundle(identity.dh_pub, identity.sig_pub, spk.id, spk.pub, spk.signature,
                          opk.id if opk else None, opk.pub if opk else None)
    return identity, spk, opk, bundle


@pytest.mark.parametrize("with_opk", [True, False])
def test_both_sides_derive_the_same_secret(with_opk):
    alice = IdentityKeys.generate()
    bob, spk, opk, bundle = make_bob(with_opk)
    result = initiate(alice, bundle)
    sk, ad = respond(bob, spk, opk, alice.dh_pub, result.ek_pub)
    assert sk == result.sk and len(sk) == 32
    assert ad == result.ad == alice.dh_pub + bob.dh_pub


def test_every_handshake_gives_a_fresh_secret():
    alice = IdentityKeys.generate()
    _, _, _, bundle = make_bob()
    assert initiate(alice, bundle).sk != initiate(alice, bundle).sk      # új EK minden alkalommal


def test_forged_signed_prekey_is_rejected():
    alice = IdentityKeys.generate()
    _, _, _, bundle = make_bob()
    bundle.spk = p.dh_keypair()[1]
    assert not verify_bundle(bundle)
    with pytest.raises(X3DHError):
        initiate(alice, bundle)


def test_swapped_identity_dh_key_is_rejected():
    """Az aláírás az ik_dh-t is lefedi: a DH identitáskulcs sem cserélhető ki észrevétlenül."""
    alice = IdentityKeys.generate()
    _, _, _, bundle = make_bob()
    bundle.ik_dh = p.dh_keypair()[1]
    with pytest.raises(X3DHError):
        initiate(alice, bundle)


def test_wrong_one_time_prekey_gives_a_different_secret():
    alice = IdentityKeys.generate()
    bob, spk, _, bundle = make_bob()
    result = initiate(alice, bundle)
    sk, _ = respond(bob, spk, OneTimePreKey.generate(7), alice.dh_pub, result.ek_pub)
    assert sk != result.sk


def test_safety_number_is_symmetric_and_key_dependent():
    a, b, c = (p.dh_keypair()[1] for _ in range(3))
    assert safety_number(a, b) == safety_number(b, a)
    assert safety_number(a, b) != safety_number(a, c)
    assert len(safety_number(a, b).replace(" ", "")) == 30
