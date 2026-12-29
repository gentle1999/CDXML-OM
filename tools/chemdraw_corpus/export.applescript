-- Open one uniquely named copy. Never use the front document or change the original.
on run argv
    set inputPath to item 1 of argv
    set destPath to item 2 of argv
    set srcFile to (POSIX file inputPath) as alias
    set destination to POSIX file destPath
    with timeout of 90 seconds
        tell application "/Applications/ChemDraw.app"
            set priorIDs to get id of every document
            -- The Mac application can finish commands without replying to the
            -- Apple event. Verify their effects instead of relying on a reply.
            ignoring application responses
                open srcFile as "CDXML"
            end ignoring
            set tmpID to missing value
            repeat with stepNum from 1 to 80
                repeat with docRef in (get every document)
                    set docID to get id of docRef
                    if docID is not in priorIDs then
                        set f to get file of docRef
                        if f is not missing value and (POSIX path of f) is inputPath then
                            set tmpID to docID
                            set tmp to contents of docRef
                            exit repeat
                        end if
                    end if
                end repeat
                if tmpID is not missing value then exit repeat
                delay 0.15
            end repeat
            if tmpID is missing value then error "Temporary input not opened as a new document."
            try
                ignoring application responses
                    save tmp in destination as "PNG"
                end ignoring
                my waitForPNG(destination)
            on error errMsg number errNum
                my closeCopy(tmpID, inputPath, destPath)
                error errMsg number errNum
            end try
            my closeCopy(tmpID, inputPath, destPath)
            return version
        end tell
    end timeout
end run

on closeCopy(tmpID, inputPath, destPath)
    tell application "/Applications/ChemDraw.app"
        repeat with docRef in (get every document)
            if (get id of docRef) is tmpID then
                set f to get file of docRef
                if f is not missing value and (POSIX path of f) is in {inputPath, destPath} then
                    ignoring application responses
                        close docRef saving no
                    end ignoring
                    repeat 80 times
                        if tmpID is not in (get id of every document) then return
                        delay 0.15
                    end repeat
                    error "ChemDraw did not close the temporary copy."
                end if
            end if
        end repeat
        error "Could not verify the temporary document for closing."
    end tell
end closeCopy


on waitForPNG(destination)
    repeat 300 times
        try
            if (read destination from -8 for 4 as string) is "IEND" then return
        end try
        delay 0.15
    end repeat
    error "ChemDraw did not finish exporting the PNG."
end waitForPNG
