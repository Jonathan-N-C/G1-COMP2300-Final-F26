import cmd              #   For building shell
import readline         #   
import rlcompleter      #   rlcomplete for set_completer in readline module
import user             #   registration module for logging in/new users
import contact
import database
import sys
import network          # for listener
import auth
import transfer
import os
import threading

# Shell for SecureDrop
# do_X methods are commands to be used
class SecureDrop(cmd.Cmd):
    # Shell displays secure_drop before input
    prompt = "secure_drop> "

    # Constructs a basic shell
    def __init__(self, session):
        super().__init__()
        self.session = session
        readline.set_completer(rlcompleter.Completer(self.__dict__).complete)
        self.pending = None

    # Display all commands and descriptions
    def do_help(self, arg):
        """List all menu options"""
        print("\"add\" -> Add a new contact")
        print("\"list\" -> List all online contacts")
        print("\"send\" -> Transfer file to contact")
        print("\"exit\" -> Exit SecureDrop")

    # Adds a new contact
    def do_add(self, arg):
        """Add a new contact"""
        if contact.addContact(database.contact_DB, self.session["aes_key"]):
            print("Contact Added.")
        
    # Lists contacts that are online
    def do_list(self, arg):
        """Lists Contacts that are online"""
        try:
            contacts = database.load_encrypted_list(database.contact_DB, self.session["aes_key"])
        except (ValueError, KeyError, TypeError):
            print("Contact list could not be verified, it may have been tampered with.")
            return

        online = auth.online_contacts(self.session, contacts)

        found = [c for c in contacts if c["email"] in online]
        if not found:
            print("No contacts are online.")
            return
        print("The following contacts are online:")
        for c in found:
            print(f"* {c['fullName']} <{c['email']}>")

    # Lists all online contacts
    def do_send(self, arg):
        """Send file to online contact"""
        parts = arg.split(maxsplit = 1)
        if len(parts) != 2:
            print("Use via: send <email> <filepath>")
            return
        email = parts[0].strip().lower()
        path = os.path.expanduser(parts[1].strip())
        if not os.path.isfile(path):
            print("File not found.")
            return

        try:
            contacts = database.load_encrypted_list(database.contact_DB, self.session["aes_key"])
        except (ValueError, KeyError, TypeError):
            print("Contact list could not be verified, it may have been tampered with.")
            return
        if not any(c["email"] == email for c in contacts):
            print("That email is not in your contacts.")
            return

        online = auth.online_contacts(self.session, contacts) # online, valid certification and added the person back
        if email not in online:
            print("Contact is not online.")
            return
        ip, port = online[email]

        try:
            sock = auth.create_tls_socket(ip, port, self.session) # mutual TLS and for list
            result = transfer.send_file(sock, path)
        except (OSError, ValueError, TypeError):
            print("Transfer failed: could not reach the contact.")
            return

        if result == "ok":
            print("File has been successfully transferred.")
        elif result == "rejected":
            print("Contact has declined the transfer request.")
        else:
            print("Transfer failed: the received file did not match.")

    # Exits the shell
    def do_exit(self, arg):
        """Exit the shell"""
        print(f"Exiting...")
        self.session = None # forget the keys before quitting
        return True

    # called by the receiver thread when somebody sends a file, returns True to accept
    def ask_accept(self, request):
        try:
            contacts = database.load_encrypted_list(database.contact_DB, self.session["aes_key"])
        except (ValueError, KeyError, TypeError):
            return False
        sender = next((c for c in contacts if c["email"] == request.get("email")), None)
        if sender is None:
            return False # Don't accept files from people not in contact list

        pending = {"event": threading.Event(), "accept": False}
        self.pending = pending
        try:
            print(f"\nContact '{sender['fullName']} <{sender['email']}>' is sending a file. Accept (y/n)?")
            answered = pending["event"].wait(timeout=60) # waits for the answer to be passed along
        finally:
            self.pending = None # always clear, even if something above fails
        return answered and pending["accept"]

    # runs before commands, if file request waiting, this is for the y/n answer
    def precmd(self, line):
        if self.pending is not None:
            self.pending["accept"] = line.strip().lower() == "y"
            self.pending["event"].set()
            return ""
        return line

    # empty line has no impact
    def emptyline(self):
        pass

    # Catches all unknown inputs
    def default(self, arg):
        """Say invalid menu option to user"""
        print(f"Invalid Menu Option")

# registering
# Startup: registration on first run, login afterward
if not database.has_list(database.user_DB):
    print("No users are registered with this client.")
    answer = input("Do you want to register a new user (y/n)? ").strip().lower()
    # register and exit program
    if answer == 'y':
        success = user.register(database.user_DB)
        print("Exiting SecureDrop.")
        sys.exit(0 if success else 1)
    # Exit if no registration
    print("Exiting SecureDrop.")
    sys.exit(0) 

# 5 signin attempts 
for attempts in range(5):
    session = user.signin(database.user_DB)
    if session is None:
        print("Email and Password Combination Invalid.\n")
    else:
        print("Welcome to SecureDrop.")
        print('Type "help" For Commands.')
        if __name__ == '__main__':
            shell = SecureDrop(session)
            port = auth.start_tls_server(session, shell.ask_accept)
            network.start_listener(port)
            shell.cmdloop()
        sys.exit(0)
print("Too many attempts. Try again later.\n")
sys.exit(1)