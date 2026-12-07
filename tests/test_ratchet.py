"""Double Ratchet: oda-vissza üzenetek, sorrendcsere, módosítás, visszajátszás."""
import os

import pytest

from e2ee import primitives as p
from e2ee.ratchet import MAX_SKIP, Header, RatchetError, RatchetState, kdf_ck, kdf_rk


def pair():
    sk, ad = os.urandom(32), os.urandom(64)
    spk_priv, spk_pub = p.dh_keypair()
    return RatchetState.init_initiator(sk, spk_pub, ad), RatchetState.init_responder(sk, spk_priv, spk_pub, ad)


def test_ping_pong_and_keys_change():
    alice, bob = pair()
    roots = {alice.rk}
    for i in range(6):
        sender, receiver = (alice, bob) if i % 2 == 0 else (bob, alice)
        text = f"üzenet {i}".encode()
        assert receiver.decrypt(*sender.encrypt(text)) == text
        roots.add(alice.rk)
    assert len(roots) == 4                      # a kezdeti + Alice három fogadáskori DH ratchet lépése


def test_responder_cannot_send_before_receiving():
    _, bob = pair()
    with pytest.raises(RatchetError):
        bob.encrypt(b"korai")


def test_same_plaintext_never_gives_same_ciphertext():
    alice, _ = pair()
    assert alice.encrypt(b"ugyanaz")[1] != alice.encrypt(b"ugyanaz")[1]


def test_out_of_order_within_one_chain():
    alice, bob = pair()
    msgs = [alice.encrypt(str(i).encode()) for i in range(5)]
    for i in (4, 0, 3, 1, 2):
        assert bob.decrypt(*msgs[i]) == str(i).encode()
    assert not bob.skipped


def test_out_of_order_across_a_dh_ratchet_step():
    alice, bob = pair()
    bob.decrypt(*alice.encrypt(b"a0"))
    late = alice.encrypt(b"a1")                 # ez késni fog
    alice.decrypt(*bob.encrypt(b"b0"))
    newer = alice.encrypt(b"a2")                # már új láncon, új DH kulccsal
    assert bob.decrypt(*newer) == b"a2"
    assert bob.decrypt(*late) == b"a1"          # a régi lánc félretett kulcsával


def test_tampering_is_detected_and_state_is_untouched():
    alice, bob = pair()
    header, ct = alice.encrypt(b"eredeti")
    before = bob.to_dict()
    with pytest.raises(p.CryptoError):
        bob.decrypt(header, ct[:-1] + bytes([ct[-1] ^ 1]))
    with pytest.raises(p.CryptoError):
        bob.decrypt(Header(header.dh, header.pn, header.n + 1), ct)
    with pytest.raises(p.CryptoError):
        bob.decrypt(Header(p.dh_keypair()[1], header.pn, header.n), ct)
    assert bob.to_dict() == before              # sikertelen visszafejtés nem változtat az állapoton
    assert bob.decrypt(header, ct) == b"eredeti"


def test_replay_is_rejected():
    alice, bob = pair()
    message = alice.encrypt(b"egyszer")
    bob.decrypt(*message)
    with pytest.raises((RatchetError, p.CryptoError)):
        bob.decrypt(*message)


def test_too_many_skipped_messages_is_rejected():
    alice, bob = pair()
    for _ in range(MAX_SKIP + 1):
        alice.encrypt(b"elveszett")
    with pytest.raises(RatchetError):
        bob.decrypt(*alice.encrypt("utolsó".encode()))


def test_state_survives_serialisation():
    alice, bob = pair()
    bob.decrypt(*alice.encrypt(b"1"))
    skipped = alice.encrypt(b"2")
    last = alice.encrypt(b"3")
    bob.decrypt(*last)
    restored = RatchetState.from_dict(bob.to_dict())
    assert restored.to_dict() == bob.to_dict()
    assert restored.decrypt(*skipped) == b"2"
    assert alice.decrypt(*restored.encrypt(b"vissza")) == b"vissza"


def test_kdf_outputs_are_independent():
    ck = os.urandom(32)
    next_ck, mk = kdf_ck(ck)
    assert len({ck, next_ck, mk}) == 3
    rk, chain = kdf_rk(os.urandom(32), os.urandom(32))
    assert rk != chain and len(rk) == len(chain) == 32
