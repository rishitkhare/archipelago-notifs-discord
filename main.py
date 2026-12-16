from dotenv import load_dotenv
import discord
from discord.ext import tasks
import os
import shlex

# custom module imports
from archipelago_site import get_recent_archipelago_actions, check_for_new_archipelago_actions
from notifications import remove_notification, parse_notif_msg, current_notifications, save_notifs_to_file, load_notifs_from_file, send_usage_help_msg
from burger_king import parse_bk_msg, load_patrons_from_bk, current_burger_king_patrons
from stats import parse_stats_msg
from datetime import datetime, timezone

# globals
recorded_actions = {}
updates_channel = None

intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents)

# fires off notifications messages for the values in "for_values" to the updates channel.
# If allow_unregistered is False, then mute any notifications that don't ping a specific user.
async def fire_notif_msgs(for_values, allow_unregistered=True):
    for update in for_values:
        # check for any matching notifications
        existingNotif = None
        for notification in current_notifications:
            if(notification.itemName.lower() == update['Item'].lower() and notification.playerName.lower() == update['Receiver'].lower()):
                existingNotif = notification

                # grab a list of every ping
                pinglist = ""
                for i in range(len(notification.usernames)):
                    if i != 0:
                        pinglist += ", "

                    pinglist += f"<@{notification.userIDs[i]}>"

                msg_content = f"# ARCHIPELAGO UPDATE!\n{pinglist}\n***{update['Finder']}*** has found ***{update['Item']}*** for ***{update['Receiver']}***!"

                print(f'sending notifcation update:\n{msg_content}\npinging: {str(notification.usernames)}')

                await updates_channel.send(msg_content)

                # now that the notif has been sent, we can remove it from the notif list
                for i in range(len(notification.usernames)):
                    await remove_notification(None, notification.itemName, notification.playerName, uname=notification.usernames[0], uid=notification.userIDs[0])

                # if an important item has been found, the receiver can become a burger king leaver
                if update['Receiver'] in current_burger_king_patrons:
                    current_burger_king_patrons.remove(update['Receiver'])

                break

        if existingNotif:
            save_notifs_to_file()

        elif allow_unregistered:
            # nobody signed up for pings, so give the message normally (if instructed)
            msg_content = f"***{update['Finder']}*** found ***\"{update['Item']}\"*** for ***{update['Receiver']}!!!***"
            print(f'sending this update:\n{msg_content}\n')
            await updates_channel.send(msg_content)

@tasks.loop(seconds=20.0)
async def archipelago_updates():
    global recorded_actions
    global updates_channel

    # if an updates channel has not been specified, skip over the routine for now.
    # This allows updates that were added before the channel was specified to stack up
    # and not be missed.
    if not updates_channel:
        return

    # scrape the data from the webpage in the most recent visit. Then, compare it against the data
    # from the last visit to see what was newly added
    updated_actions = get_recent_archipelago_actions()
    if updated_actions is not None:
        newly_added = check_for_new_archipelago_actions(recorded_actions, updated_actions)

        await fire_notif_msgs(newly_added.values())

        recorded_actions = updated_actions

    # log the time of the routine

    # Get the current UTC datetime object
    utc_now = datetime.now(timezone.utc)

    # Format the datetime object into a string
    # Example format: "2025-10-31 18:43:00 UTC"
    utc_timestamp_string = utc_now.strftime("%Y-%m-%d %H:%M:%S UTC")

    print(f"[{utc_timestamp_string}] performed scraping routine")

@client.event
async def on_ready():
    global updates_channel
    print(f'We have logged in as {client.user}')

    # updates_channel = client.guilds[0].system_channel
    if not archipelago_updates.is_running():
        archipelago_updates.start()
    else:
        print("avoiding rerunning continuous background task - already in progress.")

@client.event
async def on_message(message):
    global updates_channel

    # parses the user message for a command
    if message.content.startswith("!argo") and updates_channel and message.channel == updates_channel:
        SMART_QUOTES = str.maketrans(
            {
                "\u201c": '"',  # “
                "\u201d": '"',  # ”
                "\u2018": "'",  # ‘
                "\u2019": "'",  # ’
            }
        )

        sanitized_content = message.content.translate(SMART_QUOTES)

        args = shlex.split(sanitized_content[1:])
        argsLen = len(args)
        print(args)

        # parses command type
        if argsLen >= 2:
            if args[1].lower() == "notify":
                print("notify msg")
                await parse_notif_msg(message, args, argsLen)
            elif "bk" in args[1].lower():
                print("bk msg")
                await parse_bk_msg(message, args, argsLen)
            elif args[1].lower() == "stats":
                print("stats msg")
                await parse_stats_msg(message, args, argsLen)
            else:
                print("help msg")
                await send_usage_help_msg(message.channel)
        else:
            print("help msg")
            await send_usage_help_msg(message.channel)

    if client.user.mentioned_in(message) and message.type != discord.MessageType.reply:
        if not updates_channel:
            updates_channel = message.channel

            # attempts to fire off any important notifications that may have been missed since last time

            utc_now = datetime.now(timezone.utc)
            utc_timestamp_string = utc_now.strftime("%Y-%m-%d %H:%M:%S UTC")
            print(f"[{utc_timestamp_string}] firing off latent notifs!!")

            await fire_notif_msgs(for_values=recorded_actions.values(), allow_unregistered=False)

        updates_channel = message.channel
        await message.channel.send('Archipelago updates will now occur in this channel!')


# Main function initializes .env vars and global variables, then initializes the bot
# with the appropriate intents.
def main():
    global recorded_actions

    try:
        load_dotenv()

        recorded_actions = get_recent_archipelago_actions()

        load_notifs_from_file()
        load_patrons_from_bk()

    except Exception as e:
        print("something went wrong: ", e)
        while(True):
            pass


    client.run(os.environ['BOT_TOKEN'])


if __name__ == "__main__":
    main()


