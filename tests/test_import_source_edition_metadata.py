"""Public counts must distinguish source replacements from newly added pages."""
import ast,copy,re,unittest
from pathlib import Path

def checker():
 p=Path(__file__).resolve().parents[1]/'scripts/check.py';tree=ast.parse(p.read_text())
 fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='check_source_edition_partitions')
 ns={'re':re};exec(compile(ast.Module(body=[fn],type_ignores=[]),str(p),'exec'),ns);return ns[fn.name]

def fixture():
 old={'base':'1'*64,'extended':'2'*64};new={'base':'3'*64,'extended':'4'*64};source='9'*64
 result={'baselineVerification':{'html':3,'nodes':10,**{m:{'assemblySha256':old[m],'reviewSha256':'5'*64} for m in old}},
  'privateArchiveSha256':new['base'],'localStaticPilot':{'assemblySha256':new['extended']},'formats':{'html':4},
  'directSources':[{'sha256':source}], 'directSourceRetention':{'commit':'a'*40},
  'privateReview':{'appliedHtml':4,'nodes':15,'verifiedEditorialBundles':2,'verifiedEditorialPages':5,'verifiedEditorialNodes':15,
                   'selectedEditorialPages':3,'selectedEditorialNodes':9,'additionalTextNodes':4,'additionalAttributeNodes':4},
  'sourcePreservation':{},'editorialRetention':{'version':3,'status':'verified-ciphertext-and-manifest-retained','commit':'a'*40,
   'newHtml':2,'newNodes':7,'newAdditionalTextNodes':3,'newAdditionalAttributeNodes':4,'newRetainedIdentifierNodes':1,
   'verifiedAdditionalTextNodes':5,'verifiedAdditionalAttributeNodes':4,'retainedJapaneseNameNodes':1,
   'retainedPageVersions':5,'selectedEditorialPages':3,'unselectedRetainedPageVersions':2,'selectedEditorialPacketNodes':9,
   'selectedAdditionalTextNodes':4,'unselectedAdditionalTextNodes':1,'selectedAdditionalAttributeNodes':4,'unselectedAdditionalAttributeNodes':0,
   'unchangedPriorBundles':1,'verifiedBundles':2,'matchingCiphertextAndManifestFiles':4,'newCloudBundles':0,'newDirectBundles':1,
   'newBundles':[{}],'revisedBundles':[]},
  'editorialDelta':{'version':2,'previousAppliedNodes':10,'appliedNodes':15,'newSourceEditionHtml':2,'newSourceEditionNodes':7,
   'newlyTranslatedHtml':1,'replacedSourceHtml':1,'newlyTranslatedNodes':4,'replacementNodes':3,'previousReplacedNodes':2,
   'newSourceAdditionalAttributeNodes':4,'newSourceRetainedIdentifierNodes':1,'textPreservation':{}}}
 for mode in old:
  result['sourcePreservation'][mode]={'version':2,'status':'verified-explicit-later-official-source-selection','sourceScope':'pandorasaga.com/',
   'sourceBundleSha256':source,'sourceRun':'local-'+source,'previousAssemblySha256':old[mode],'assemblySha256':new[mode],
   'reviewedSourceRecords':4,'previousOrderedInputCount':2,'orderedInputCount':3,'previousAlternateRecords':1,'alternateRecords':3,
   'additionalAlternateRecordsBeyondReplacements':0,'previousSelectedCaptures':5,'selectedCaptures':7,'unchangedSelectedCaptures':3,
   'addedSelectedCaptures':2,'replacedCaptures':2,'newUniqueHtmlPayloads':1,'addedPreviouslyCapturedHtmlPayloadRecords':0,
   'previousRawBytesChecked':1000,'rawBytesChecked':1100,'previousInputRelativeOrderPreserved':True,'previousInputPrefixPreserved':False,
   'allPriorSourcePackagesByteIdentical':True,'allPriorRawCaptureBytesVerified':True,'priorAlternateCapturesPreserved':True,
   'allPriorCapturesRemainSelected':False,'sourceInputInventorySha256':'b'*64,'reviewedSourceFormats':{'html':2,'css':1,'image':1},
   'addedFormats':{'html':1,'image':1},'replacedFormats':{'html':1,'css':1},
   'html':{'previous':3,'current':4,'unchanged':2,'replaced':1,'added':1,'removed':0}}
  result['editorialDelta']['textPreservation'][mode]={'version':2,'status':'verified-explicit-source-edition-text-partition',
   'sourceBundleSha256':source,'previousReviewSha256':'5'*64,'controlReviewSha256':'6'*64,'verifiedExistingHtml':3,
   'unchangedExistingHtml':2,'preservedPriorTextHtml':2,'replacedExistingHtml':1,'changedExistingHtml':1,'newHtml':1,
   'removedHtml':0,'correctedExistingHtml':0,'correctedExistingNodes':0,'allPriorTranslatedBodiesUnchanged':False,
   'unchangedExistingNodes':8,'previousReplacedNodes':2,'replacementNodes':3,'newNodes':4,
   'newAdditionalTextNodes':2,'replacementAdditionalTextNodes':1,'previousReplacedAdditionalTextNodes':1,
   'newAdditionalAttributeNodes':2,'replacementAdditionalAttributeNodes':2,'previousReplacedAdditionalAttributeNodes':0,'netNodeDelta':5}
 return result

class SourceEditionMetadataTests(unittest.TestCase):
 def setUp(self):self.check=checker()
 def test_valid_partition_keeps_versions_and_selected_counts_separate(self):
  self.check(fixture());self.check({'sourcePreservation':{'base':{'version':1},'extended':{'version':1}}})
 def test_replacements_cannot_be_claimed_unchanged_or_added(self):
  for field,value in [('allPriorCapturesRemainSelected',True),('replacedCaptures',0),('sourceScope','fans.example/'),('previousInputRelativeOrderPreserved',False),('alternateRecords',1),('sourceBundleSha256','8'*64)]:
   with self.subTest(field=field):
    row=fixture();row['sourcePreservation']['base'][field]=value
    with self.assertRaises(AssertionError):self.check(row)
 def test_old_source_nodes_cannot_be_counted_as_new_translations(self):
  for field,value in [('newNodes',6),('replacementNodes',2),('allPriorTranslatedBodiesUnchanged',True),('unchangedExistingNodes',10),('replacedExistingHtml',0),('netNodeDelta',True)]:
   with self.subTest(field=field):
    row=fixture();row['editorialDelta']['textPreservation']['extended'][field]=value
    with self.assertRaises(AssertionError):self.check(row)
 def test_retained_editorials_and_english_counts_do_not_equal_current_selection(self):
  for field,value in [('selectedEditorialPages',5),('unselectedRetainedPageVersions',0),('verifiedAdditionalTextNodes',4),('selectedAdditionalAttributeNodes',3),('matchingCiphertextAndManifestFiles',2),('retainedJapaneseNameNodes',0)]:
   with self.subTest(field=field):
    row=fixture();row['editorialRetention'][field]=value
    with self.assertRaises(AssertionError):self.check(row)

if __name__=='__main__':unittest.main()
