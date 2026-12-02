# Personal Portfolio

A personal portfolio website created as part of an academic assignment. It showcases information about me, my skills, projects, and contact details.

**[Visit the website](https://iseyne.github.io/web-portfolio/)**

## Features

- Responsive layout for desktop and mobile devices.
- Light and dark themes.
- Navigation between page sections.
- Project cards with repository links and technology badges.
- Skills section organized into categories.
- Contact links to GitHub, Telegram, and email.
- A shared illustrated word board at `/magic`. Visitors can view it, and each user who signs in with Yandex ID can leave and edit one word.

## Technologies

- **HTML5** — page structure and semantic markup.
- **Tailwind CSS** — utility-first styling.
- **CSS3** — component styling, responsive design, animations, and color themes.
- **Flask** — portfolio server, Yandex ID sign-in, and board API.
- **SQLite** — shared word storage.

## Projects

The portfolio currently features the following projects:

- [Archiver-Huffman](https://github.com/Iseyne/Archiver-Huffman) — an educational Rust archiver implementing Huffman compression.
- [NetAnalysys](https://github.com/Iseyne/NetAnalysys) — a Rust-based graph analyzer with a terminal user interface.
- [Marline](https://github.com/Iseyne/marline) — a Rust deduplication library I contribute to.

## Project Structure

```text
.
├── assets/
│   ├── icons/
│   │   ├── favicon.svg
│   │   ├── github.svg
│   │   ├── moon.svg
│   │   ├── sun.svg
│   │   └── telegram.svg
│   └── images/
│       ├── grid-dark.svg
│       ├── grid.svg
│       └── photo.jpg
├── css/
├── js/
├── templates/
├── app.py
├── word_board.py
├── requirements.txt
├── index.html
├── LICENSE
└── README.md
```

## Running Locally

From the project directory, create a Python environment, install dependencies, and start Flask.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app app run
```

Open [the portfolio](http://localhost:5000/) or [the word board](http://localhost:5000/magic). The portfolio loads Tailwind CSS from its CDN. The board updates from Flask every 2.5 seconds and stores its words in `instance/words.sqlite3`.

### Enabling Yandex ID

1. [Register a web app for authentication](https://yandex.ru/dev/id/doc/ru/register-auth) with Yandex. Add the `login:info` permission and set the Redirect URI to `http://localhost:5000/auth/yandex/callback` for local use.
2. Run `cp .env.example .env` and fill in `YANDEX_CLIENT_ID` and `YANDEX_CLIENT_SECRET`. Generate the value for `SECRET_KEY` with `python -c "import secrets; print(secrets.token_hex(32))"`.
3. Restart Flask and use `http://localhost:5000` in the browser so that the host matches the callback. Open `/magic` and sign in to add a word.

## Deployment

The [GitHub Pages portfolio](https://iseyne.github.io/web-portfolio/) is a static version. The interactive board needs a Flask host with persistent storage for `instance/`. When deploying it, set the same public HTTPS callback URL in Yandex and `YANDEX_REDIRECT_URI`.

---

© 2026 Andrey Ovechkin

<p align="center">
  <a href="#personal-portfolio">Back to top ↑</a>
</p>
