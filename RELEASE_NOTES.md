# 2026-12-05
- Rev 1 to Rev 0 conversion is back for those who don't have the Rev 0 disc. It builds the unmodded Rev 0 disc separately if you're building the PPF. No CHD support for it tho.
- Fast forward garbled the skill name box at the top because it wasn't meant to last that long in the normal game. So it disappears faster by default now and if you want it to still be readable you can enable the option that slows down the game to the original speed while the box is shown.
- Fixed negotiation lines that belonged to someone else:
  - Everyone's "Spell card!" line was the previous party member's (Eriko said Mark's "Spell card! Hit me!").
  - Lots of the answers when a demon asks for an item were another member's or repeated someone else's, like "Yes." where it should be "Okay!"
- Option to see a WEAK! and RESIST! when well you hit a weakness or a resistance. Fixes it better in your mind especially when the texts for them are forced to be tiny.
- New mod for displaying what the item does the Persona. Like an extra skill or status changes. Like the PSP version. Is it too much QOL?

# 2026-11-23
- Fixed the game freezing when the spell card list opens with a full card pack (discarding or trading a card).
- Fixed skill and attack names showing an empty box with Battle Speedup on.
- Skill and attack names now stay up as long as at normal speed with Battle Speedup or Fast Forward Battle Animations.

# 2026-11-22-2
- Fixed running fast in the overworld with Overworld Run Speed sometimes sliding you out of town and into a loop of "that's the way out of town" messages.

# 2026-11-22
- Party join and help confirmations now ask what you actually picked, like in the PSP version. Saying no to Brown no longer asks if you're sure you want him to join. Saying No to the confirmation now takes you back to the question (or turns the help down) instead of just going with whatever you answered last.
- Fixed the level up screen being hidden behind an empty black bar when a battle was won on AUTO with Battle Speedup or Fast Forward Battle Animations.
- You now have a second chance without resetting the console if you fuck up your choices in something that can lead to a bad ending. :) It does feel very odd tho, but it's just what the PSP version has.

# 2026-11-21-2
- Fixed saving on a new slot sometimes freezing the game with the Unified Save Menu.

# 2026-11-21
- Fixed some texts that silently failed to inject. (Missing translations)
- More mods that let you be faster, if you hate art like me.

# 2026-11-20-2
- Shows when a skill misses to not confuse you if it missed or if it was nulled or something.
- Updated a few demon names to the more standard ones.
  - Pyro Jack -> Jack-o'-Lantern
  - Laksmi -> Lakshmi
  - Ame no Uzume -> Ame-no-Uzume
  - Seiryuu -> Seiryu

# 2026-11-20
- Reworked the patcher.
  - New patch format called p1mod.
  - Separate Base, Latin Alphabet, English Translation and optional mod layers.
- Small font version of the game that handles the text better because of the amount of space it's given.
- Even further improved typography.
  - Fixed some bugs with spaces being where they shouldn't and removed where they shouldn't.
  - Fancy quotes!
  - Just generally better wrapping.
 - Restored speech hearts from the Japanese script.
- Raiho and Reiho, incorrectly called that in the PSP translation, are now called Heeho and Heehoko.
- Doubles battle and negotiation text speed. This should've been in the last update, but I forgot they had a different engine there.
- You can now have the battle and negotiation text looks slightly more like the normal text boxes by having the same inset as them.
- Run in Dungeons now supports integer speeds from 2× to 4×.
- Added adjustable Softer Menu Sounds, defaulting to 75%.
- Added Skip the Agastya Tree Menu, which opens the save list directly. Previously just came in with Unified Saves.
- PSP Items (Clean Salt and Emergency Exit) and Skills (Estoma and Traesto), taken from Redeted.
- PSP Dub! Both for FMVs and for the audios in battle.
- You can now play with most of the other mods in Japanese if you so wish!
- Fixed one missing line (dwell between consciousness and unconsciouness), caused by the timing in Japanese being a bit odd and me not speaking Japanese.

# 2026-11-15
- Much much better text wrapping in all areas!
- Fixed some bugs in the text porting, including a certain character having wrong "Name:" things.
- Slight adjustments to the script in the name of better wrapping.
- Better text wrapping and timing in subtitles!
- Removed a sentence from the Philemon opening because it's not in the PS1 script and it made it kind of too long.
- Minor bug fix with the description of some weapons.
- PPF patches! You can build a PPF patch instead of applying it fully to the original Rev 0 disc (we can still downgrade Rev 1 to 0 for you but you have to keep it as a separate file), so that you don't have to continously replace one file. Enable it on DuckStation by going Settings -> Console -> CD-ROM Emulation -> Apply Image Patches! You can now even update it without having to manually choose the file again and again (Chromium only).

# 2026-11-14
- Fixed the game freezing when you pick a demon to talk to with CONTACT.
- Fixed ANALYZE sometimes crashing the game, or filling the screen with big colourful polygons for a moment. It got more likely the more you used ANALYZE and fought in the same battle. (Both bugs had the same cause: the ANALYZE board drew leftover garbage text for a frame when opening, and the battle ran out of room for text.)
- The battle can no longer break its graphics when a screen has a lot of text at once. If it ever runs out of room, a few letters are skipped for that frame instead.
- Two-column menus (casino, card game, fusion, tips...) now line up their second column exactly: "Go back" no longer sits a bit to the right of "Controls".
- Small text uses the right font in more places:
  - Labels (ATK, HIT, DEF, EVA, MATK, MDEF, the ANALYZE labels, rank and kind) and demon races now use the game's original font, but variable width.
  - Names (items, skills, Personas, demons) and the traits line keep the regular one.
  - The ANALYZE header shows the race in the original font and the demon's name in the regular one.
  - The names in the title screen's Load list now use the variable-width font.
- Eriko's status screen shows her full surname, Kirishima, instead of "Eriko K.".
- Fixed small text disappearing from long menus when scrolling.
- Fast forward is now its own option in the patcher, separate from Battle speedup.
- The Western controls patch is taken out of the patcher for now: the buttons drawn on screen (like the △ on the Persona list) don't follow the swap yet. I'm sorry :( and I'm sorry for letting it in without changing everything.
- Convenience Store now fits in the map labels!
- Debug patch: battles now check their own graphics data every frame and stop with a red square if something breaks, so testing catches bugs right when they happen.
- More adjustments to the dialogue wrapping.
- More usage of the wait times in dialogue from the original release.
- Some slight bug fixes in duplicated waits in dialogue, and failure to respect the Name: usage scheme in dungeon text.

# 2026-11-13
- Added a Western controls patch: Circle to Cross, Triangle to Square and vice-versa. Like a lame western PlayStation release.
- Doubles text speed to match the fact that Japanese text has about half as many characters as its English equivalent. The game is like a lot faster because of that. This is the more accurate to the original game way to do it btw.
- Adjusted text wrapping to make it more natural. Too complicated to explain the changes exactly here, but it includes:
  - Bug fixes on some space removals.
  - Merges more text boxes to match the Japanese PS1 textbox division.
  - Copies waits from the PSX in stuff like ellipses (not perfect but they're in good enough positions), to match the tone more, especially with the merged boxes (in the PSP a lot of those use new boxes to give that effect instead).
  - Other minor-ish preferences on where the wrap the text into a new line to try to be more legible.
- Analyze
  - ATK, MAG ATK, etc are now VWF.
  - Skills are now not capped to 10 characters anymore.
  - Space after the demon's race.
  - Traits is now plural and has a :
- Slightly better dealing with memory cards being inserted and removed while on the save screen.
- Faster FMV subtitle rendering! Even the moon transition is basically at fullspeed now without overclocking!
- Possible fixes for possible bugs that could possibly affect real hardware. (Can't test that!)
- Translated credits and missing subtitle hooks there. I'm so sorry they weren't there before.
- From Redeted's work: the battlespeed MOD patch now let's you press Start to speedup the battle animations even more. Works way better with overclocking.
- New MOD patch, Attack range, which lets you see your attack range for all skills, gun, sword and items.
- See explanation choice in the casino is now positioned properly.

# 2026-11-11-2
- Fixed the game freezing on real hardware and accurate emulators when a menu with VWF small text (like the item list) is drawn. The text was sent to the GPU in chunks too big for it, which only some emulators (like DuckStation) tolerated.
- Fixed another possible freeze with VWF small text when a screen draws it in more than one layer, where new text could overwrite text the GPU was still about to draw.
- Fixed two spots in the VWF small text code that could miscalculate on real hardware if an interrupt landed at the wrong moment.
- Fixed some place names on the map looking squashed, with a compressed extra copy of the label drawn beside them.

# 2026-11-11
- Fixed the text in the location tooltip repeating itself at the edge of the screen.

# 2026-11-10-3
- Fixed missing line and fixed the porting of another two.

# 2026-11-10-2
- Fixed missing sprites for Mark in the black Mark patch. Including his full body one at the ending.

# 2026-11-10
- Fixed crash on analyse. It was because of problems with the memory mapping, it was touching things it shouldn't
- Fixed text spilling into the wrong places, such as the "Can't" from "Can't talk right now..." getting into "Flatter" and becoming "FlattCan't". Also because of problems with the memory mapping.

# 2026-11-09
- There are less MTL lines now. The ones that remain are basically only very short that are basically impossible to translate as anything else.
- Fixed two sets of choices to fit properly on screen. One of them was a very important one.
- Fixed some line breaks in areas where they aren't allowed.
- Fixed repeated demon negotiation choices because the game rejected their addresses.
- Fixed potential issues I'm too dumb to explain.
- Fixed truncated Persona names during negotiation.
- Fixed truncated demon names in the screen you get when you have to replace a demon's card. Also made it VWF.
- Item acquire text is now VWF.
- Fixed "You have \[Number\] coins." and similar texts, they previously said "\[Number\]" because of bad porting practices.

# 2026-11-07
- Fixed multiple misplaced translation lines. I'm so sorry I let that slip.
- Extended the limit of the name and surname of the player to 8 characters each.
- Fixed the L1 L2 R1 R2 screens in the battle. They're now translated and VWF.
- Fixed the Persona status screens showing the incorrect Persona names in some situations.
- Fixed multiple different Persona status screens that were not using VWF.
- Fixed a Persona status screen that was showing one line of gibberish for everything.
- Added MOD patches: running in dungeons, allow skipping FMVs,
and up as upper right movement in the isometric areas (like the PSP version had as an option).
- Split the Double rewards and Halve encounters into two separate things.
- Fixed some texts not being injected because they were too long.
- Fixed some texts being cut off because they were too long.
- Fixed commas not being allowed in the smallfont in some contexts.
- Fixed stupid typo ConvinienceStore -> C-Store in the map.
I meant to have it as ConvenienceStore because the space caused the text to be too long for the map text renderer
and I failed to fix that, but I mistyped it and didn't notice. The e made it too long still tho so C-store it is.
- Split the Mikage Police Station string so it can be called that in the overworld, but in the map subtitle it's just Police Station.
Similar to how the game already did with Mikage Hospital.
