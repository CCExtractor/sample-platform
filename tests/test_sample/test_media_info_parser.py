from collections import OrderedDict
from unittest import mock

from mod_sample.media_info_parser import (InvalidMediaInfoError,
                                          MediaInfoFetcher)
from tests.base import BaseTestCase


class MockSample:
    """Mock sample object."""

    def __init__(self):
        self.sha = 'sha'
        self.filename = 'filename'


MOCK_MediaInfoFetcher = mock.MagicMock()


class TestMediaInfoFetcher(BaseTestCase):
    """Test MediaInfoFetcher behaviour."""

    @mock.patch('mod_sample.media_info_parser.open')
    @mock.patch('mod_sample.media_info_parser.os')
    @mock.patch('mod_sample.media_info_parser.xmltodict')
    def test_init(self, mock_xml, mock_os, mock_open):
        """Test initialisation of MediaInfoFetcher."""
        mock_xml.parse.return_value = {'MediaInfo': 'test'}

        MediaInfoFetcher(MockSample())

        mock_os.path.join.assert_called_once()
        mock_os.path.isfile.assert_called_once()
        mock_xml.parse.assert_called_once_with(mock_open().__enter__().read())

    @mock.patch('mod_sample.media_info_parser.open')
    @mock.patch('mod_sample.media_info_parser.os')
    @mock.patch('mod_sample.media_info_parser.xmltodict')
    def test_init_invalid_media_xml(self, mock_xml, mock_os, mock_open):
        """Test initialisation of MediaInfoFetcher with wrong media xml."""
        mock_xml.parse.side_effect = Exception

        with self.assertRaises(InvalidMediaInfoError):
            MediaInfoFetcher(MockSample())

        mock_os.path.join.assert_called_once()
        mock_os.path.isfile.assert_called_once()
        mock_xml.parse.assert_called_once_with(mock_open().__enter__().read())

    @mock.patch('mod_sample.media_info_parser.open')
    @mock.patch('mod_sample.media_info_parser.os')
    @mock.patch('mod_sample.media_info_parser.xmltodict')
    def test_init_invalid_media_info_path(self, mock_xml, mock_os, mock_open):
        """Test initialisation of MediaInfoFetcher with wrong media info file."""
        mock_os.path.isfile.return_value = False

        with self.assertRaises(InvalidMediaInfoError):
            MediaInfoFetcher(MockSample())

        mock_os.path.join.assert_called_once()
        mock_os.path.isfile.assert_called_once()
        mock_xml.parse.assert_not_called()

    def test_get_media_info(self):
        """Test get_media_info without forced parsing."""
        MOCK_MediaInfoFetcher.reset_mock()

        result = MediaInfoFetcher.get_media_info(MOCK_MediaInfoFetcher, False)

        MOCK_MediaInfoFetcher._process_tracks.assert_not_called()
        self.assertEqual(len(result), 4)

    def test_get_media_info_forced(self):
        """Test get_media_info with forced parsing."""
        MOCK_MediaInfoFetcher.reset_mock()

        result = MediaInfoFetcher.get_media_info(MOCK_MediaInfoFetcher, True)

        MOCK_MediaInfoFetcher._process_tracks.assert_called_once()
        self.assertEqual(len(result), 4)

    def test__process_tracks_file_key_error(self):
        """Test _process_tracks method with key error in self.media_info."""
        # set new mocks to eradicate interference with other usage
        MOCK_MediaInfoFetcher = mock.MagicMock()
        MOCK_MediaInfoFetcher.media_info = {}

        with self.assertRaises(InvalidMediaInfoError):
            MediaInfoFetcher._process_tracks(MOCK_MediaInfoFetcher)

    def test__process_tracks_no_track(self):
        """Test _process_tracks method with no track in media info file."""
        # set new mocks to eradicate interference with other usage
        MOCK_MediaInfoFetcher = mock.MagicMock()
        MOCK_MediaInfoFetcher.media_info = {'media': OrderedDict()}

        with self.assertRaises(InvalidMediaInfoError):
            MediaInfoFetcher._process_tracks(MOCK_MediaInfoFetcher)

    def test__process_tracks(self):
        """Test _process_tracks method with valid information."""
        # set new mocks to eradicate interference with other usage
        MOCK_MediaInfoFetcher = mock.MagicMock()
        MOCK_MediaInfoFetcher.media_info = {'media': OrderedDict([('track', ['track1'])])}

        MediaInfoFetcher._process_tracks(MOCK_MediaInfoFetcher)

        MOCK_MediaInfoFetcher._process_track.assert_called_once_with('track1')

    def test__process_tracks_single_track(self):
        """Test _process_tracks parses a lone track, which xmltodict returns as a mapping."""
        fetcher = MediaInfoFetcher.__new__(MediaInfoFetcher)
        fetcher.parsed = False
        fetcher.general_track = {}
        track = {'@type': 'General', 'Format': 'MPEG-4', 'FileSize': '1048576'}
        fetcher.media_info = {'media': {'track': track}}

        MediaInfoFetcher._process_tracks(fetcher)

        self.assertEqual(fetcher.general_track, {'Format': 'MPEG-4', 'FileSize': '1.0 MB'})

    def test__process_tracks_multiple_tracks(self):
        """Test _process_tracks parses every track when xmltodict returns a list."""
        fetcher = MediaInfoFetcher.__new__(MediaInfoFetcher)
        fetcher.parsed = False
        fetcher.general_track = {}
        fetcher.video_tracks = []
        tracks = [
            {'@type': 'General', 'Format': 'MPEG-4', 'FileSize': '1048576'},
            {'@type': 'Video', 'ID': '1', 'Format': 'AVC'},
        ]
        fetcher.media_info = {'media': {'track': tracks}}

        MediaInfoFetcher._process_tracks(fetcher)

        self.assertEqual(fetcher.general_track, {'Format': 'MPEG-4', 'FileSize': '1.0 MB'})
        self.assertEqual(fetcher.video_tracks, [{'name': 'ID: 1', 'value': {'Format': 'AVC'}}])

    def test__process_track_not_ordereddict(self):
        """Test _process_track method for invalid track."""
        MOCK_MediaInfoFetcher.reset_mock()
        track = {'@type': 'InvalidTrack'}

        result = MediaInfoFetcher._process_track(MOCK_MediaInfoFetcher, track)

        self.assertIsNone(result)

    def test__process_track_missing_type(self):
        """Test _process_track method for track missing type."""
        MOCK_MediaInfoFetcher.reset_mock()
        track = OrderedDict()

        with self.assertRaises(InvalidMediaInfoError):
            MediaInfoFetcher._process_track(MOCK_MediaInfoFetcher, track)

    def test__process_track_general(self):
        """Test _process_track method for general track."""
        MOCK_MediaInfoFetcher.reset_mock()
        track = OrderedDict([('@type', 'General')])

        MediaInfoFetcher._process_track(MOCK_MediaInfoFetcher, track)

        MOCK_MediaInfoFetcher._process_general.assert_called_once_with(track)

    def test__process_track_video(self):
        """Test _process_track method for video track."""
        MOCK_MediaInfoFetcher.reset_mock()
        track = OrderedDict([('@type', 'Video')])

        MediaInfoFetcher._process_track(MOCK_MediaInfoFetcher, track)

        MOCK_MediaInfoFetcher._process_video.assert_called_once_with(track)

    def test__process_track_audio(self):
        """
        Test _process_track method for audio track.

        This is currently not supported.
        """
        MOCK_MediaInfoFetcher.reset_mock()
        track = OrderedDict([('@type', 'Audio')])

        MediaInfoFetcher._process_track(MOCK_MediaInfoFetcher, track)

        MOCK_MediaInfoFetcher._process_audio.assert_not_called()

    def test__process_track_text(self):
        """Test _process_track method for text track."""
        MOCK_MediaInfoFetcher.reset_mock()
        track = OrderedDict([('@type', 'Text')])

        MediaInfoFetcher._process_track(MOCK_MediaInfoFetcher, track)

        MOCK_MediaInfoFetcher._process_text.assert_called_once_with(track)

    def test__process_generic(self):
        """Test replacement of key '_' with " " using _process_generic method."""
        MOCK_MediaInfoFetcher.reset_mock()
        keys = ['some_key', 'FileSize', 'Duration']
        track = OrderedDict([('some_key', 'test'), ('FileSize', '1048576'), ('Duration', '60')])

        result = MediaInfoFetcher._process_generic(MOCK_MediaInfoFetcher, track, keys)
        self.assertEqual(result['some key'], track['some_key'])
        self.assertEqual(result['FileSize'], '1.0 MB')
        self.assertEqual(result['Duration'], '1m 0s')

    def test__process_general(self):
        """Test _process_general method."""
        MOCK_MediaInfoFetcher.reset_mock()
        track = {}
        key_list = ['Format', 'FileSize', 'Duration', 'CodecID']

        MediaInfoFetcher._process_general(MOCK_MediaInfoFetcher, track)

        MOCK_MediaInfoFetcher._process_generic.assert_called_once_with(track, key_list)

    def test__process_video(self):
        """Test _process_video method."""
        MOCK_MediaInfoFetcher.reset_mock()
        track = {
            'Width': 10,
            'Height': 10,
            'Format': 'mp4',
            'FrameRate': '30',
            'FrameRate_mode': 'fps',
            'ScanType': 'test',
            'ScanOrder': 'vertical',
            'ID': 'test'
        }
        key_list = ['DisplayAspectRatio', 'Encoded_Library', 'Duration', 'CodecID']

        MediaInfoFetcher._process_video(MOCK_MediaInfoFetcher, track)

        MOCK_MediaInfoFetcher._process_generic.assert_called_once_with(track, key_list)
        MOCK_MediaInfoFetcher.video_tracks.append.assert_called_once()

    def test__process_text(self):
        """Test _process_text method."""
        MOCK_MediaInfoFetcher.reset_mock()
        track = {'ID': 'test'}
        key_list = ['Format', 'MenuID', 'MuxingMode']

        MediaInfoFetcher._process_text(MOCK_MediaInfoFetcher, track)

        MOCK_MediaInfoFetcher.caption_tracks.append.assert_called_once()
        MOCK_MediaInfoFetcher._process_generic.assert_called_once_with(track, key_list)

    @mock.patch('mod_sample.media_info_parser.sys')
    def test_generate_media_xml_windows(self, mock_sys):
        """Raise error when generating media info xml for windows."""
        mock_sys.platform = 'windows'

        with self.assertRaises(InvalidMediaInfoError):
            MediaInfoFetcher.generate_media_xml(MockSample())

    @mock.patch('mod_sample.media_info_parser.open')
    @mock.patch('mod_sample.media_info_parser.subprocess')
    @mock.patch('mod_sample.media_info_parser.sys')
    def test_generate_media_xml_not_file(self, mock_sys, mock_subprocess, mock_open):
        """Raise error when media_info_path is not a file."""
        mock_sys.platform = 'linux'

        with self.assertRaises(InvalidMediaInfoError):
            MediaInfoFetcher.generate_media_xml(MockSample())

        mock_open.assert_called_once()
        mock_subprocess.Popen.assert_called_once()

    @mock.patch('mod_sample.media_info_parser.MediaInfoFetcher')
    @mock.patch('mod_sample.media_info_parser.etree')
    @mock.patch('mod_sample.media_info_parser.os')
    @mock.patch('mod_sample.media_info_parser.open')
    @mock.patch('mod_sample.media_info_parser.subprocess')
    @mock.patch('mod_sample.media_info_parser.sys')
    def test_generate_media_xml(self, mock_sys, mock_subprocess, mock_open, mock_os, mock_etree,
                                mock_media_info_fetcher):
        """Test generate_media_xml method with valid information."""
        mock_sys.platform = 'linux'
        mock_os.path.isfile.return_value = True
        response = MediaInfoFetcher.generate_media_xml(MockSample())

        self.assertEqual(response, mock_media_info_fetcher())
        mock_open.assert_called_once()
        mock_subprocess.Popen.assert_called_once()
        mock_os.path.isfile.assert_called_once()
        mock_etree.parse.assert_called_once()
