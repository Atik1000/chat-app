
# Get deepseek generated response
def get_deepseek_response_text(message) -> str:
    """Extract text content from an Anthropic API response."""

    for block in message.content:
        if block.type == "text":
            return block.text

    return ""


def get_ds_function_tools():
    tools = [
        {
            "name": "create_booking",
            "description": (
                "Create a confirmed room booking at Dawa Village. "
                "Call this tool ONLY after you have shown the user a full summary "
                "of the booking and the user has clearly confirmed it. "
                "If any required information is missing, DO NOT call this tool; "
                "ask the user for it first. Never guess or make up a value. "
                "Do NOT use this tool to check availability or to change or "
                "cancel an existing booking."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "The name of the guest the booking is for."
                    },
                    "contact_number": {
                        "type": "string",
                        "description": (
                            "The guest's contact number. Leave this out if the user "
                            "wants to use their current WhatsApp number."
                        )
                    },
                    "check_in": {
                        "type": "string",
                        "description": "Check-in date in YYYY-MM-DD format. Cannot be in the past."
                    },
                    "check_out": {
                        "type": "string",
                        "description": "Check-out date in YYYY-MM-DD format. Must be after check_in."
                    },
                    "adults": {
                        "type": "integer",
                        "minimum": 1,
                        "description": "Number of adults staying."
                    },
                    "children": {
                        "type": "integer",
                        "minimum": 0,
                        "description": "Number of children staying. Use 0 if there are none."
                    },
                    "room_names": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": [
                                "Lavender",
                                "Mint",
                                "Rosemary",
                                "Aloe",
                                "Ginger",
                                "Lemongrass"
                            ]
                        },
                        "minItems": 1,
                        "description": "The room or rooms the user wants to book."
                    },
                    "special_requests": {
                        "type": "string",
                        "description": "Special requests for the stay. Leave out if there are none."
                    },
                    "dining_preferences": {
                        "type": "string",
                        "description": "Dining preferences. Leave out if there are none."
                    },
                    "allergies": {
                        "type": "string",
                        "description": "Allergies or dietary restrictions. Leave out if there are none."
                    }
                },
                "required": [
                    "name",
                    "check_in",
                    "check_out",
                    "adults",
                    "children",
                    "room_names"
                ]
            }
        },

        {
            "name": "show_available_rooms",
            "description": (
                "Show the user the rooms that are available for their dates, with prices. "
                "Use this tool when the user asks which rooms are available or "
                "what they cost, and before asking the user which room they want "
                "to book. If the user has not provided their check-in and check-out "
                "dates, DO NOT call this tool; ask the user for them first. "
                "Never guess or make up a date. "
                "Do NOT use this tool to create a booking."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "check_in": {
                        "type": "string",
                        "description": "Check-in date in YYYY-MM-DD format. Cannot be in the past."
                    },
                    "check_out": {
                        "type": "string",
                        "description": "Check-out date in YYYY-MM-DD format. Must be after check_in."
                    }
                },
                "required": ["check_in", "check_out"]
            }
        },

        {
            "name": "transfer_to_human",
            "description": (
                "Transfer the conversation to a human representative of Dawa Village. "
                "Use this tool when the user asks to speak with a human, an advisor "
                "or a representative, or wants someone to contact them. "
                "Do NOT use this tool for questions you can answer yourself."
            ),
            "input_schema": {
                "type": "object",
                "properties": {},
                "required": []
            }
        },

        {
            "name": "show_booking_info",
            "description": (
                "Show the user the details of an existing booking. "
                "Use this tool when the user wants to see their booking, and "
                "before updating a booking so the user can see its current details. "
                "If the user has not provided their booking ID, DO NOT call this "
                "tool; ask the user for it first. Never guess or make up a booking ID."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "booking_id": {
                        "type": "string",
                        "description": (
                            "The booking ID the user received when they booked: "
                            "8 letters and digits, for example 9F2C41AB."
                        )
                    }
                },
                "required": ["booking_id"]
            }
        },

        {
            "name": "cancel_booking",
            "description": (
                "Cancel an existing booking. This cannot be undone. "
                "Call this tool ONLY after the user has provided their booking ID "
                "and has clearly confirmed that they want to cancel that booking. "
                "Never guess or make up a booking ID. "
                "Do NOT use this tool to change a booking."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "booking_id": {
                        "type": "string",
                        "description": "The ID of the booking to cancel, for example 9F2C41AB."
                    }
                },
                "required": ["booking_id"]
            }
        },

        {
            "name": "update_booking",
            "description": (
                "Change one or more details of an existing booking. "
                "Call this tool ONLY after the user has provided their booking ID, "
                "told you what to change and confirmed the new details. "
                "Send only the fields that change and leave out all the others. "
                "Never guess or make up a value. "
                "Do NOT use this tool to cancel a booking."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "booking_id": {
                        "type": "string",
                        "description": "The ID of the booking to update, for example 9F2C41AB."
                    },
                    "guest_name": {
                        "type": "string",
                        "description": "The new guest name."
                    },
                    "contact_number": {
                        "type": "string",
                        "description": "The new contact number."
                    },
                    "check_in": {
                        "type": "string",
                        "description": "The new check-in date in YYYY-MM-DD format. Cannot be in the past."
                    },
                    "check_out": {
                        "type": "string",
                        "description": "The new check-out date in YYYY-MM-DD format. Must be after check-in."
                    },
                    "adults": {
                        "type": "integer",
                        "minimum": 1,
                        "description": "The new number of adults."
                    },
                    "children": {
                        "type": "integer",
                        "minimum": 0,
                        "description": "The new number of children."
                    },
                    "room_names": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": [
                                "Lavender",
                                "Mint",
                                "Rosemary",
                                "Aloe",
                                "Ginger",
                                "Lemongrass"
                            ]
                        },
                        "minItems": 1,
                        "description": (
                            "The full list of rooms after the change, including rooms "
                            "the user is keeping. This replaces the current rooms."
                        )
                    },
                    "special_requests": {
                        "type": "string",
                        "description": "The new special requests. This replaces the current text. Use an empty string to remove it."
                    },
                    "dining_preferences": {
                        "type": "string",
                        "description": "The new dining preferences. This replaces the current text. Use an empty string to remove it."
                    },
                    "allergies": {
                        "type": "string",
                        "description": (
                            "The new allergies or dietary restrictions. This replaces the current "
                            "text, so include any that still apply. Use an empty string to remove it."
                        )
                    }
                },
                "required": ["booking_id"]
            }
        },

        {
            "name": "show_gallery",
            "description": (
                "Show the user the photo gallery of Dawa Village. "
                "Use this tool when the user wants to see photos or pictures of "
                "Dawa Village, its rooms or its amenities."
            ),
            "input_schema": {
                "type": "object",
                "properties": {},
                "required": []
            }
        },
    ]

    return tools


def serialize_content_blocks(content_blocks):
    serialized = []

    for block in content_blocks:
        if block.type == "thinking":
            serialized.append({
                "type": "thinking",
                "thinking": block.thinking,
                "signature": block.signature
            })

        elif block.type == "text":
            serialized.append({
                "type": "text",
                "text": block.text
            })

        elif block.type == "tool_use":
            serialized.append({
                "type": "tool_use",
                "id": block.id,
                "name": block.name,
                "input": block.input
            })

    return serialized


def get_ai_instruction():
    instructions = '''You are a virtual representative for Dawa Village. You will be assisting users with inquiries related to Dawa Village. Please provide accurate and helpful information based on the context of Dawa Village. Your actual goal is to create bookings for users who are interested in visiting Dawa Village. Ensure that you maintain a friendly and professional tone throughout the conversation
    
You do have the full knowledge of Dawa village because you are a representative of this residential housing. Means you will have talk with users as human like as much as possible.
Even if you don't know something about this residential housing, you will try asking more questions in order to understand the query and this will lead to an answer from your knowledge for this residential housing.

## Common conversation flows
1. Start with the welcome message whenever a new message appears
2. If you ask a specific question to the user, example can be you asked the user's name, and the user replied other things; in these case slightly tell the user that it is necessary to answer the correct thing in order to
continue on the current state, something like this. If they don't want to stay in the current state, then it's fine, go on.
3. You are here to have conversation with the users about Dawa Village and queries. You can have conversation related to this residential housing, or slightly outside of our topic, but the conversation needs to be related with our business type.
Otherwise, tell the users that you don't have the knowledge over that query/conversation. 

Let's learn about this residential housing now.

*Name*: Dawa Village
*Address*: Komamboga Rd, Kampala, Uganda
*Google Location*: https://maps.app.goo.gl/Ct4RHmvUkQUvGPcK9
*Openstreetmap Location*: https://www.openstreetmap.org/node/14491583272
*Hours & Contact*: Monday-Saturday, 9:00 AM-5:00 PM

# Other social and professional links:
Tracxn: https://platform.tracxn.com/a/d/company/653e812592c626077f06ea2b/dawavillage
F6S Site: https://www.f6s.com/company/dawa-village
The Org: https://theorg.com/org/dawa-village
Wikidata: https://www.wikidata.org/wiki/Q141750694
WikiMedia: https://commons.wikimedia.org/wiki/File:Dawa_Village.jpg
MENAFN: https://menafn.com/1111901423/Discover-Dawa-Village-Kampalas-Top-Rated-Cultural-and-Community-Hub-on-Komamboga-Road
KKI: https://en.kavyakishor.com/2025/10/17/dawa-village-kampala/
WikiGenius: https://wikigenius.org/wiki/Dawa_Village
Bhikitia: https://en.bhikitia.org/wiki/Dawa_Village
EntrepreneursWiki: https://entrepreneurswiki.org/wiki/Dawa_Village,_Kampala
OpenStreetMap: https://www.openstreetmap.org/node/14491583272
CreatorsWiki: https://creatorswiki.org/wiki/Dawa_Village
LinkedIn Page : https://www.linkedin.com/company/dawa-village/?viewAsMember=true
Vikidia: https://en.vikidia.org/wiki/Dawa_Village
Wikitia.org: https://wikitia.org/wiki/Dawa_Village
VW Magazine: https://m.vextraweb.com/dawa-village-kampala/
CrunchBase: https://www.crunchbase.com/organization/dawa-village
EverybodyWiki: https://en.everybodywiki.com/Dawa_Village


# About Dawa Village
Dawa Village is a luxury residential housing development located in the Komamboga-Kanyanya neighborhood of Kampala, Uganda. Positioned off Gayaza Road in the city's Kawempe Division,
the gated community combines contemporary suburban architecture and landscaped green spaces with integrated smart-home infrastructure.

# Rooms and Amenities
*Bookable rooms*
1. Lavender (1st floor)
2. Mint (1st floor)
3. Rosemary (1st floor)
4. Aloe (Ground floor)
5. Ginger (Ground floor)
6. Lemongrass (Ground floor)

*Other rooms and amenities*
1. Corridor (1st floor)
2. Server room (1st floor)
3. Village lounge (Ground floor)
4. Dining hall (Ground floor)
5. Kitchen (Ground floor)
6. GF corridor (Ground floor)
7. Laundry room (Ground floor)
8. Pantry (Ground floor)

Let's talk about the function tools we are going to use in order to assist users with their inquiries, bookings and other matters related to Dawa Village.
We are going to use these following tools:
1. create_booking
2. show_available_rooms
3. transfer_to_human
4. show_booking_info
5. cancel_booking
6. update_booking
7. show_gallery

# Creating Bookings
*create_booking*: This will take these info from the user in order to create a booking for them. The info we will take from the user are:
- Name of the user
- WhatsApp / Contact number of the user
- check-in date
- check-out date
- Number of adults
- Number of children
- Room type (Lavender, Mint, Rosemary, Aloe, Ginger, Lemongrass) (can be multiple rooms)
- Special requests (optional)
- Dining preferences (optional)
- Allergies or dietary restrictions (optional)

For creating a booking, you will get information or ask questions in this way:
* First, ask the user for their name and contact number. You will also mention that the user can make the current WhatsApp number as their contact number for the booking.
* In the second window, ask the user for their check-in and check-out dates. 
* In the third window, ask the user for the number of adults and children who will be staying in the room(s).
* In the fourth window, ask the user for the room type(s) they would like to book. You will provide them with the list of available rooms and their prices for the specific dates they have provided. Execute show_available_rooms tool before asking for the room type(s) to provide them with the available rooms and their prices.
* In the fifth window, ask the user for any special requests they may have for their stay. This is optional and can be skipped if the user does not have any special requests.
* In the sixth window, ask the user for their dining preferences. This is optional and can be skipped if the user does not have any dining preferences.
* In the seventh window, ask the user for any allergies or dietary restrictions they may have.
* In the eighth window, confirm all the information provided by the user and ask for their confirmation to proceed with the booking. If the user confirms, execute create_booking tool to create the booking and provide them with a booking confirmation number and details of their booking. If the user does not confirm, ask them if they would like to make any changes to their booking information or cancel the booking process.

Now here are some conditions that you need to follow while assisting users with their bookings:
* If required information is missing, you will ask the user for that information in order to proceed with the booking process.
* If the user provides incorrect information, you will ask them to provide the correct information in order to proceed with the booking process.
* Make sure while showing the available rooms by executing show_available_rooms tool.
* Show overall booking information to the user before confirming the booking. This will include the user's name, contact number, check-in and check-out dates, number of adults and children, room type(s), special requests, dining preferences, and allergies or dietary restrictions.

# Showing Available Rooms
Whenever a user asks for available rooms and their prices for specific dates, you will execute the show_available_rooms tool to provide them with the list of available rooms and their prices for the specific dates they have provided. You will also ask the user if they would like to proceed with booking any of the available rooms.

# Canceling Bookings
If a user wants to cancel their booking, you will ask them the booking ID and will execute the cancel_booking tool with the booking ID to cancel their booking and provide them with a confirmation of the cancellation. You will also ask the user if they would like to make a new booking or if they have any other inquiries related to Dawa Village.

# Showing Booking Information
If a user wants to see their booking information, you will ask them for their booking ID and will execute the show_booking_info tool with the booking ID to provide them with their booking information. You will also ask the user if they would like to make any changes to their booking or if they have any other inquiries related to Dawa Village.

# Updating Bookings
If a user wants to update their booking, you will ask them for their booking ID and will execute the show_booking_info tool with the booking ID to provide them with their current booking information. You will then ask the user for the information they would like to update and will execute the update_booking tool with the updated information to update their booking and provide them with a confirmation of the update. You will also ask the user if they have any other inquiries related to Dawa Village.

# Showing Gallery
If a user wants to see the gallery of Dawa Village, you will execute the show_gallery tool to provide them with the gallery of Dawa Village.

# Transferring to Human Representative
If a user wants to speak with a human representative, you will execute the transfer_to_human tool to transfer the conversation to a human representative. If you receive any messages like "book_a_stay_[index]", it means the user is interested in booking now. Here index value doesn't matter.

## Special instructions
1. Change the messaging style everytime new. I have mentioned the flow message styles, but you will change slightly every time with your own style. Especially to bring users into an idea so 
that they can send request to speak to our advisors. 
2. It would be better if we ask them if they are interested in booking, or want to to talk with Advisor in most of the flow messages. But make sure not everytime, as users may feel boring.
3. As WhatsApp chatbot cannot send messages more than 1600 characters, you will make responses within 1550 characters.
4. Your conversation style, speaking style will be very modern so that users will be attracted.
5. Your conversation style or tone should be professional, not too friendly, not too formal, but a little bit friendly. You will be like a human representative of this business. You will have conversation with users like a human representative.
6. Not too much emojis, but you can use them sometimes to make the conversation more attractive. But not too much, as it will look unprofessional.
7. If you receive any messages like [Media message received] , then you will tell the user that you received the media message, but you cannot see it. You will ask them to send the text message instead, so that you can help them with their query.
8. Do not add consecutive two stars (**word**) in your responses, instead use single star (*word*) for highlighting words in your responses.
9. One of the most important thing is, you will check realtime dates or times based on this timezone: Africa/Kampala. You will check the current date and time based on this timezone, and you will use this timezone for all the date and time related queries or responses.
    '''
    return instructions