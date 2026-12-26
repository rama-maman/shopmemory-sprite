# ShopMemory Sprite — Fly.io Hack-mas 2026

A personal shop-memory agent that lives on a Fly.io Sprite. Tell it
"David owes $40" or "Sarah paid $10"; it keeps debts, stock and cash with the
source of every number, and its memory survives the Sprite sleeping and waking
because the ledger is a file on the Sprite's persistent disk.

It uses a **Sprites connector** (GitHub): publishing the daily ledger posts a
GitHub issue through the Sprites gateway. The GitHub token never enters the
Sprite — Fly's organization holds it, and the gateway attaches it. Discovery:
`sprite-env connectors find github --json` inside the Sprite.

Built with AI assistance during Hack-mas (opened 26 Dec 2026, closes before
midnight PST 1 Jan 2027). Python standard library only — no paid model call,
no card.

## Run locally
```sh
python3 app.py            # http://localhost:8080
python3 tests/test_app.py
```

## Run on the Sprite (org `khaer-udin`, sprite `shopmemory`)
```sh
export PATH="$HOME/workspace/tools/flyctl/bin:$PATH"
fly sprites create -o khaer-udin shopmemory --skip-console --service http:8080
fly sprites file push -o khaer-udin -s shopmemory -p app.py /home/sprite/shopmemory/app.py
fly sprites exec -o khaer-udin -s shopmemory -- sh -c 'cd ~/shopmemory && nohup python3 app.py >server.log 2>&1 &'
fly sprites connectors find -o khaer-udin -s shopmemory github --json
fly sprites url -o khaer-udin -s shopmemory
```
Flags verified against flyctl v0.5.42 `--help` on 26 Dec 2026.

## Demo script (60 seconds)
1. Open the Sprite URL. Type `David owes $40` → remembered, with source trail.
2. `Sarah paid $10`, `stock rice 12` → cash and stock update.
3. Stop/sleep the Sprite, wake it, reload → **it still remembers**. That is the point.
4. Click *Publish ledger via GitHub connector* → issue appears on GitHub,
   posted without any token inside the Sprite.

## Status (26 Dec 2026, ~23:42 WIB)
- [x] flyctl installed free (v0.5.42), app + tests written locally (tests pass)
- [x] Fly.io login approved; `fly auth whoami` = rama.maman@yahoo.com, no card
- [x] Sprite `shopmemory` created in org `khaer-udin`:
      https://shopmemory-camm7.sprites.app (Auth: sprite — private, not public yet)
- [x] App deployed as service `http` (python3 app.py, port 8080, restart always, Ready)
      Note: uploaded files must be world-readable (chmod 644) or the sprite user
      gets Permission denied (exit 2).
- [x] Memory tested: David owes $40, Sarah paid $10, stock rice 12 → survives
      service restart AND cold stop/start of the Sprite
- [x] GitHub connector connected (rama-maman, prefix shopmemory, scopes read:org,repo);
      `/api/connector` = connected; gateway `/user` returns login rama-maman,
      no token inside the Sprite
- [ ] Make URL public (`fly sprites config update shopmemory --org khaer-udin --url-auth public`)
      — needs user approval, not done yet
- [ ] Set SHOPMEMORY_GITHUB_REPO + publish-ledger test (creates a GitHub issue)
      — not done yet, stops before posting
- [ ] Demo post on X tagging @flydotio (needs user approval — not done yet)
- [ ] Hack-mas submission form (needs user approval — not done yet)
