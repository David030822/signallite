"""Fiókok, titkosított állapotfájl, és a teljes rendszer valódi HTTP szerverrel."""
import copy
import threading

import pytest

from e2ee import primitives as p
from e2ee import storage
from e2ee.account import Account, ProtocolError
from e2ee.client import ServerClient, ServerError
from e2ee.server import serve
from e2ee.x3dh import PreKeyBundle


def bundle_of(account, with_opk=True):
    reg = account.registration()
    opk = reg["opks"][0] if with_opk and reg["opks"] else None
    return PreKeyBundle.from_dict({**{k: reg[k] for k in ("ik_dh", "ik_sig", "spk_id", "spk", "spk_sig")},
                                   "opk_id": opk["id"] if opk else None, "opk": opk["key"] if opk else None})


def connected():
    alice, bob = Account.create("alice"), Account.create("bob")
    alice.start_session("bob", bundle_of(bob))
    assert bob.decrypt(alice.encrypt("bob", "szia")) == ("alice", "szia")
    assert alice.decrypt(bob.encrypt("alice", "szia!")) == ("bob", "szia!")
    return alice, bob


def test_first_messages_carry_prekey_header_until_first_reply():
    alice, bob = Account.create("alice"), Account.create("bob")
    alice.start_session("bob", bundle_of(bob))
    first, second = alice.encrypt("bob", "1"), alice.encrypt("bob", "2")
    assert first["type"] == second["type"] == "prekey"
    assert bob.decrypt(second) == ("alice", "2")            # akár a második érkezik meg előbb
    assert bob.decrypt(first) == ("alice", "1")
    alice.decrypt(bob.encrypt("alice", "válasz"))
    assert alice.encrypt("bob", "3")["type"] == "msg"


def test_one_time_prekey_is_single_use():
    alice, carol, bob = Account.create("alice"), Account.create("carol"), Account.create("bob")
    same_bundle = bundle_of(bob)
    alice.start_session("bob", same_bundle)
    carol.start_session("bob", same_bundle)                  # ugyanazt az OPK-t kapta (hibás szerver)
    bob.decrypt(alice.encrypt("bob", "első"))
    with pytest.raises(ProtocolError):
        bob.decrypt(carol.encrypt("bob", "második"))


def test_session_without_one_time_prekey_still_works():
    alice, bob = Account.create("alice"), Account.create("bob", opk_count=0)
    alice.start_session("bob", bundle_of(bob))
    assert bob.decrypt(alice.encrypt("bob", "3 DH")) == ("alice", "3 DH")


def test_changed_identity_is_rejected():
    alice, bob = connected()
    impostor = Account.create("alice")
    impostor.start_session("bob", bundle_of(bob))
    with pytest.raises(ProtocolError):
        bob.decrypt(impostor.encrypt("bob", "én vagyok Alice"))
    assert bob.decrypt(alice.encrypt("bob", "még mindig én"))[1] == "még mindig én"


def test_unknown_sender_and_garbage_first_message_create_no_session():
    alice, bob = Account.create("alice"), Account.create("bob")
    alice.start_session("bob", bundle_of(bob))
    message = alice.encrypt("bob", "x")
    message["ct"] = p.b64(b"\x00" * 40)
    with pytest.raises(p.CryptoError):
        bob.decrypt(message)
    assert "alice" not in bob.sessions
    with pytest.raises(ProtocolError):
        bob.decrypt({"type": "msg", "from": "mallory", "header": message["header"], "ct": message["ct"]})


def test_post_compromise_security():
    alice, bob = connected()
    thief = copy.deepcopy(bob)
    assert thief.decrypt(alice_msg := alice.encrypt("bob", "még látható"))[1] == "még látható"
    bob.decrypt(alice_msg)
    alice.decrypt(bob.encrypt("alice", "új DH kulcs"))
    with pytest.raises(p.CryptoError):
        thief.decrypt(alice.encrypt("bob", "már nem látható"))


def test_state_file_round_trip_and_wrong_password(tmp_path):
    alice, bob = connected()
    path = str(tmp_path / "alice.bin")
    storage.save(path, "helyes jelszó", alice)
    raw = open(path, "rb").read()
    assert alice.identity.dh_priv not in raw and b"sessions" not in raw      # tényleg titkosítva van
    restored = storage.load(path, "helyes jelszó")
    assert bob.decrypt(restored.encrypt("bob", "betöltés után"))[1] == "betöltés után"
    with pytest.raises(p.CryptoError):
        storage.load(path, "rossz jelszó")
    open(path, "wb").write(raw[:-1] + bytes([raw[-1] ^ 1]))
    with pytest.raises(p.CryptoError):
        storage.load(path, "helyes jelszó")


@pytest.fixture
def server():
    httpd, state = serve("127.0.0.1", 0, verbose=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield ServerClient(f"http://127.0.0.1:{httpd.server_address[1]}"), state
    httpd.shutdown()


def test_end_to_end_over_http(server):
    client, state = server
    alice, bob = Account.create("alice", 3), Account.create("bob", 3)
    assert client.register(alice) == 3 and client.register(bob) == 3

    alice.start_session("bob", client.fetch_bundle("bob"))
    assert client.status()["users"]["bob"]["opks"] == 2                 # egy OPK-t kiadott és törölt
    client.send("bob", alice.encrypt("bob", "titkos üzenet"))
    client.send("bob", alice.encrypt("bob", "még egy"))

    stored = str(state.queues["bob"])
    assert "titkos" not in stored                                         # a szerver nem látja a tartalmat
    messages, _ = client.fetch(bob)
    assert [bob.decrypt(m) for m in messages] == [("alice", "titkos üzenet"), ("alice", "még egy")]
    assert client.fetch(bob)[0] == []                                     # letöltés után törlődik

    client.send("alice", bob.encrypt("alice", "megkaptam"))
    assert alice.decrypt(client.fetch(alice)[0][0]) == ("bob", "megkaptam")


def test_server_checks_signatures(server):
    client, _ = server
    alice, bob, mallory = Account.create("alice"), Account.create("bob"), Account.create("bob")
    client.register(alice)
    client.register(bob)
    with pytest.raises(ServerError):
        client.register(mallory)                    # a "bob" név már más identitáskulcshoz tartozik
    fake_bob = Account.create("bob")
    with pytest.raises(ServerError):
        client.fetch(fake_bob)                      # más nem töltheti le Bob üzeneteit
    with pytest.raises(ServerError):
        client.fetch_bundle("nincs-ilyen")


def test_bundles_run_out_of_one_time_prekeys(server):
    client, _ = server
    bob = Account.create("bob", 1)
    client.register(bob)
    assert client.fetch_bundle("bob").opk is not None
    assert client.fetch_bundle("bob").opk is None   # elfogyott: innentől 3 DH
    bob.new_one_time_prekeys(2)
    assert client.register(bob) == 2                # utántöltés


def test_scripted_demo_runs_clean():
    from demo import bemutato
    for step in bemutato.STEPS:
        step()
