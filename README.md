# uwulock-bot

A small Discord bot that "uwulocks" a user: while a member is locked, the bot
deletes each message they send and immediately reposts it through a channel
webhook — same display name, same avatar — with the text uwuified.

The webhook is the whole trick. A normal bot reply would read as the bot
talking about someone; a webhook message renders as though the user said it
themselves, which is the joke.

Status: early. Locking, unlocking and listing work; everything else is future
scope.
