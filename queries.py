FIRST_PAGE_QUERY = """
query RewardsActivityHomeFirstPage($featureFlags: ActivityHomeFeatureFlags) {
  activityHome(featureFlags: $featureFlags) {
    __typename
    ...on ActivityHomePage {
      __typename
      results {
        __typename
        sections {
          __typename
          ...on ActivityHomePageSection {
            sectionTitle
            sectionItems {
              __typename
              ...on RewardsBroadcastBanner {
                id
                iconUrl
                title
                bannerMessage: message
                elevationType
                canDismiss
                primaryCta {
                  label
                  url
                  isExternalUrl
                  onCtaClickAnalytics {
                    __typename
                  }
                }
                analytics {
                  eventCategory
                  eventDescription
                }
              }
              ...on InlineActivityBanner {
                inlineBannerId
                inlineBannerLeadingIcon {
                  __typename
                  ...on HostedIcon {
                    url
                  }
                }
                inlineBannerTrailingIcon {
                  __typename
                  ...on LocalAsset {
                    iconName
                  }
                }
                inlineBannerTitle
                inlineBannerDescription
                inlineBannerActionUrl
                inlineBannerActionLabel
                inlineBannerBackgroundColor
                inlineBannerIsDismissible
              }
              ...on RewardsActivityItem {
                __typename
                id
                activityDetailsId
                showChevron
                description
                displayDate
                pointsValuePrefix
                pointsValue
                displayValueHandling
                highlights {
                  __typename
                  description
                  iconUrl
                  style
                  value
                }
                icon
                iconUrl
                message
                receipt {
                  receiptSource
                }
                transactionType
                transaction {
                  amountAsDollars
                  origin
                }
              }
            }
          }
        }
        nextPageToken
      }
      onLoadDeepLinkUrl
    }
    ...on ActivityErrorEmptyState {
      __typename
      emptyStateIconAsset {
        __typename
        ...on HostedIcon {
          url
        }
      }
      emptyStateTitle
      emptyStateMessage
      emptyStateBottomSheet {
        title
        dismissButtonLabel
        helpCta {
          label
          url
        }
        items {
          iconUrl
          text
        }
      }
    }
  }
}
"""

NEXT_PAGE_QUERY = """
query RewardsActivityHomeNextPage($pageToken: String!, $featureFlags: ActivityHomeFeatureFlags) {
  activityHomeNextPage(pageToken: $pageToken, featureFlags: $featureFlags) {
    __typename
    sections {
      __typename
      ...on ActivityHomePageSection {
        sectionTitle
        sectionItems {
          __typename
          ...on RewardsBroadcastBanner {
            id
            iconUrl
            title
            bannerMessage: message
            elevationType
            canDismiss
            primaryCta {
              label
              url
              isExternalUrl
              onCtaClickAnalytics {
                __typename
              }
            }
            analytics {
              eventCategory
              eventDescription
            }
          }
          ...on InlineActivityBanner {
            inlineBannerId
            inlineBannerLeadingIcon {
              __typename
              ...on HostedIcon {
                url
              }
            }
            inlineBannerTrailingIcon {
              __typename
              ...on LocalAsset {
                iconName
              }
            }
            inlineBannerTitle
            inlineBannerDescription
            inlineBannerActionUrl
          }
          ...on RewardsActivityItem {
            __typename
            id
            activityDetailsId
            showChevron
            description
            displayDate
            pointsValuePrefix
            pointsValue
            displayValueHandling
            highlights {
              __typename
              description
              iconUrl
              style
              value
            }
            icon
            iconUrl
            message
            receipt {
              receiptSource
            }
            transactionType
            transaction {
              amountAsDollars
              origin
            }
          }
        }
      }
    }
    nextPageToken
  }
}
"""

RECEIPT_DETAILS_QUERY = """
      query ActivityDetails(
        $id: String!,
        $featureFlags: ActivityDetailsFeatureFlags!
      ) {
        activityDetails(id: $id, featureFlags: $featureFlags) {
          __typename
          defaultTabSelection
          tabs {
            __typename
            label
            navigationTitle
            navigationTitleAltText
            page {
              __typename
              ... on ActivityBreakdown {
                __typename
                cards {
                  __typename
                  ... on ActivityBreakdownCardTotalPoints {
                    __typename
                    pointsTitle
                    pointsSubtitle
                    pointsIconUrl
                    pointsDescription
                    locationTitle
                    locationIconUrl
                    altText
                  }
                  ... on ActivityBreakdownCardPointsSectionList {
                    __typename
                    sections {
                      __typename
                      altText
                      pointsHeader {
                        __typename
                        description
                        note
                        value
                      }
                      pointsLineItems {
                        __typename
                        title
                        description
                        iconUrl
                        campaignCode
                        altText
                      }
                    }
                  }
                  ... on ActivityBreakdownCardPoints {
                    __typename
                    pointsHeader {
                      __typename
                      bonusPoints {
                        __typename
                        value
                        description
                        note
                      }
                      basePoints {
                        __typename
                        value
                        description
                        note
                      }
                      altText
                    }
                    pointsLineItems {
                      __typename
                      title
                      description
                      iconUrl
                      campaignCode
                      altText
                    }
                    accordionOffset
                  }
                  ... on ActivityBreakdownCardBenefitsEnjoyed {
                    __typename
                    benefitsTitle
                    benefitsLineItems {
                      __typename
                      title
                      subtitle
                      iconUrl
                      altText
                    }
                    accordionOffset
                  }
                  ... on ActivityBreakdownCardHelp {
                    __typename
                    helpTitle
                    helpNote
                    helpCta {
                      __typename
                      label
                      url
                    }
                  }
                  ... on ActivityBreakdownInfoCard {
                    __typename
                    title
                    description
                    primaryCta {
                      __typename
                      label
                      url
                    }
                    secondaryCta {
                      __typename
                      label
                      url
                    }
                  }
                }
              }
              ... on ReceiptDetails {
                __typename
                details {
                  __typename
                  ... on ReceiptDetailsHeader {
                    __typename
                    iconUrl
                    title
                    content
                    division
                    storeNo
                  }
                  ... on ReceiptDetailsTotal {
                    __typename
                    total
                  }
                  ... on ReceiptDetailsItems {
                    __typename
                    header {
                      __typename
                      description
                      amount
                    }
                    items {
                      __typename
                      prefixChar
                      description
                      amount
                    }
                  }
                  ... on ReceiptDetailsSummary {
                    __typename
                    discounts {
                      __typename
                      prefixChar
                      description
                      amount
                    }
                    summaryItems {
                      __typename
                      prefixChar
                      description
                      amount
                    }
                    gst {
                      __typename
                      prefixChar
                      description
                      amount
                    }
                    receiptTotal {
                      __typename
                      prefixChar
                      description
                      amount
                    }
                  }
                  ... on ReceiptDetailsInfo {
                    __typename
                    header {
                      __typename
                      prefixChar
                      description
                      amount
                    }
                    info {
                      __typename
                      prefixChar
                      description
                      amount
                    }
                  }
                  ... on ReceiptDetailsSavings {
                    __typename
                    savings
                    tagline
                    summaryItems {
                      __typename
                      description
                      amount
                      prefixChar
                    }
                  }
                  ... on ReceiptDetailsCoupon {
                    __typename
                    headerImageUrl
                    footer
                    sections {
                      __typename
                      sectionTitle
                      details
                    }
                    barcode {
                      __typename
                      value
                      type
                    }
                  }
                  ... on ReceiptDetailsFooter {
                    __typename
                    barcode {
                      __typename
                      value
                      type
                    }
                    transactionDetails
                    abnAndStore
                  }
                }
              }
              ... on OnlineReceiptDetails {
                __typename
                cards {
                  __typename
                  ... on OnlineReceiptTotalCard {
                    __typename
                    total
                  }
                  ... on OnlineReceiptHeaderCard {
                    __typename
                    iconUrl
                    heading
                    subheading
                  }
                  ... on OnlineReceiptOrderCard {
                    __typename
                    orderTitle: title {
                      __typename
                      description
                      value
                    }
                    orderItems {
                      __typename
                      description
                      value
                      indentLevel
                      strikethrough
                    }
                  }
                  ... on OnlineReceiptDepartmentCard {
                    __typename
                    proofOfAge {
                      __typename
                      description
                      value
                    }
                    departmentDescription: description {
                      __typename
                      description
                      value
                    }
                    departmentBlocks {
                      __typename
                      departmentTitle: department {
                        __typename
                        description
                        value
                      }
                      departmentItems {
                        __typename
                        description
                        value
                        indentLevel
                        strikethrough
                      }
                    }
                  }
                  ... on OnlineReceiptSubstitutionsCard {
                    __typename
                    substitutionTitle: title {
                      __typename
                      description
                      value
                    }
                    totalCount
                    substitutionDescription: description {
                      __typename
                      description
                      value
                    }
                    substitutionItems {
                      __typename
                      description
                      value
                      indentLevel
                      strikethrough
                    }
                    footer
                  }
                  ... on OnlineReceiptOutOfStockCard {
                    __typename
                    outOfStockTitle: title {
                      __typename
                      description
                      value
                    }
                    totalCount
                    outOfStockDescription: description {
                      __typename
                      description
                      value
                    }
                    outOfStockItems {
                      __typename
                      description
                      value
                      indentLevel
                      strikethrough
                    }
                    footer
                  }
                  ... on OnlineReceiptSummaryCard {
                    __typename
                    subtotal {
                      __typename
                      subtotalItems {
                        __typename
                        description
                        value
                        indentLevel
                        strikethrough
                      }
                    }
                    invoiceTotal {
                      __typename
                      invoiceTotalDescription
                      invoiceTotalValue
                      gstDescription
                      gstValue
                      invoiceTotalItems {
                        __typename
                        description
                        value
                        indentLevel
                        strikethrough
                      }
                    }
                  }
                  ... on OnlineReceiptNoteCard {
                    __typename
                    notes
                  }
                  ... on ReceiptMarkdownCard {
                    __typename
                    content
                  }
                  ... on ReceiptBarcodeCard {
                    __typename
                    barcode {
                      __typename
                      value
                      type
                    }
                    texts
                  }
                }
              }
              ... on ActivityDetailsTabError {
                __typename
                title
                message
                enableRetry
              }
            }
          }
        }
      }
    
"""
