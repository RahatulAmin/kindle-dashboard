.bail on
BEGIN IMMEDIATE;
DELETE FROM associations WHERE handlerId='org.kindledashboard'
    OR (handlerId='com.lab126.generic.extractor' AND contentId='GL:*.kdash');
DELETE FROM properties WHERE handlerId='org.kindledashboard'
    OR (handlerId='archive.displaytags.mimetypes' AND value='Kindle Dashboard');
DELETE FROM mimetypes WHERE ext='kdash';
DELETE FROM extenstions WHERE ext='kdash';
DELETE FROM handlerIds WHERE handlerId='org.kindledashboard';
COMMIT;
