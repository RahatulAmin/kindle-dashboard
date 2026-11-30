.bail on
BEGIN IMMEDIATE;
INSERT OR IGNORE INTO handlerIds VALUES('org.kindledashboard');
INSERT OR REPLACE INTO properties VALUES('org.kindledashboard','lipcId','org.kindledashboard');
INSERT OR REPLACE INTO properties VALUES('org.kindledashboard','jar','/opt/amazon/ebook/booklet/KindleDashboardBooklet.jar');
INSERT OR REPLACE INTO properties VALUES('org.kindledashboard','maxUnloadTime','45');
INSERT OR REPLACE INTO properties VALUES('org.kindledashboard','maxGoTime','60');
INSERT OR REPLACE INTO properties VALUES('org.kindledashboard','maxPauseTime','60');
INSERT OR REPLACE INTO properties VALUES('org.kindledashboard','default-chrome-style','NH');
INSERT OR REPLACE INTO properties VALUES('org.kindledashboard','unloadPolicy','unloadOnPause');
INSERT OR REPLACE INTO properties VALUES('org.kindledashboard','extend-start','Y');
INSERT OR REPLACE INTO properties VALUES('org.kindledashboard','searchbar-mode','transient');
INSERT OR REPLACE INTO properties VALUES('org.kindledashboard','supportedOrientation','U');
INSERT OR REPLACE INTO mimetypes VALUES('kdash','MT:image/x.kdash');
INSERT OR REPLACE INTO extenstions VALUES('kdash','MT:image/x.kdash');
INSERT OR REPLACE INTO properties VALUES('archive.displaytags.mimetypes','image/x.kdash','Kindle Dashboard');
INSERT OR REPLACE INTO associations VALUES('com.lab126.generic.extractor','extractor','GL:*.kdash','true');
INSERT OR REPLACE INTO associations VALUES('org.kindledashboard','application','MT:image/x.kdash','true');
COMMIT;
