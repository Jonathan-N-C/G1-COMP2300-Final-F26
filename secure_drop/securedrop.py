import cmd              #   For building shell
import readline         #   
import rlcompleter      #   rlcomplete for set_completer in readline module
import user             #   registration module for logging in/new users
import contact
import database
import sys
import network          # for listener
import transfer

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

        online = network.discover(self.session["email"])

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
        print(f"Send")
    
    # Exits the shell
    def do_exit(self, arg):
        """Exit the shell"""
        print(f"Exiting...")
        self.session = None # forget the keys before quitting
        return True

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
            server_sock, transfer_port = transfer.make_server_socket()
            transfer.start_receiver(server_sock, lambda request: True) # just always accepting for now 
            network.start_listener(session["email"], transfer_port)
            SecureDrop(session).cmdloop()
        sys.exit(0)
print("Too many attempts. Try again later.\n")
sys.exit(1)